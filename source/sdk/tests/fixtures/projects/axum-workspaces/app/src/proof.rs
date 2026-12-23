//! Audit and cache assertions for the generated HTTP routes.
use crate::{call, ALICE, BOB};
use axum::Router;
use sea_orm::{ConnectionTrait, DatabaseConnection, DbBackend, Statement, TransactionTrait};
use std::{
    collections::HashMap,
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex, RwLock,
    },
    time::Duration,
};
use workspace_api::{
    audit::{AuditSink, Entry, Outcome},
    models::{
        OrganizationActive, OrganizationPublicKind, OrganizationWorkspace,
        OrganizationWorkspaceView,
    },
    ApiError,
};

#[derive(Default)]
pub struct Log {
    unavailable: AtomicBool,
    entries: Mutex<HashMap<String, Entry>>,
}

#[async_trait::async_trait]
impl AuditSink for Log {
    async fn reserve(&self, entry: &Entry) -> Result<(), ApiError> {
        if self.unavailable.load(Ordering::SeqCst) {
            return Err(ApiError::bad_request("secret sink error"));
        }
        assert_eq!(entry.outcome, Outcome::Pending);
        let old = self
            .entries
            .lock()
            .unwrap()
            .insert(entry.request_id.clone(), entry.clone());
        assert!(old.is_none());
        Ok(())
    }
    async fn complete(&self, entry: &Entry) -> Result<(), ApiError> {
        let mut events = self.entries.lock().unwrap();
        let previous = events.get_mut(&entry.request_id).unwrap();
        assert_eq!(previous.outcome, Outcome::Pending);
        assert_eq!(previous.time, entry.time);
        assert_eq!(previous.operation, entry.operation);
        assert_eq!(previous.actor, entry.actor);
        previous.outcome = entry.outcome;
        Ok(())
    }
}

async fn number(db: &DatabaseConnection, sql: &'static str) -> i64 {
    db.query_one_raw(Statement::from_string(DbBackend::Postgres, sql))
        .await
        .unwrap()
        .unwrap()
        .try_get("", "n")
        .unwrap()
}

async fn private_count(db: &DatabaseConnection) -> i64 {
    number(db, "SELECT count(*) AS n FROM dryv_read_cache WHERE operation = '#/operations/organization.Active'").await
}

async fn active(router: &Router, actor: &str) -> OrganizationActive {
    let data = call(router, actor, "GET", "/active", "", 200).await;
    let [row]: [OrganizationActive; 1] = serde_json::from_slice(&data).unwrap();
    row
}

async fn kinds(db: &DatabaseConnection, router: &Router, actor: &str) -> i64 {
    let data = call(router, actor, "GET", "/kinds", "", 200).await;
    let _: [OrganizationPublicKind; 2] = serde_json::from_slice(&data).unwrap();
    number(db, "SELECT xmin::text::bigint AS n FROM dryv_read_cache WHERE operation = '#/operations/organization.Kinds'").await
}

pub async fn isolation(
    db: &DatabaseConnection,
    router: &Router,
    scope: &RwLock<Option<String>>,
    log: &Log,
    mine: &str,
    other: &str,
) {
    // Audit reservation is mandatory before any write and a sink error is never exposed.
    log.unavailable.store(true, Ordering::SeqCst);
    let error = call(
        router,
        "alice",
        "POST",
        "/organizations",
        r#"{"name":"forbidden"}"#,
        500,
    )
    .await;
    assert!(!String::from_utf8_lossy(&error).contains("secret"));
    log.unavailable.store(false, Ordering::SeqCst);
    call(
        router,
        "alice",
        "POST",
        "/organizations",
        "sensitive-invalid-data",
        400,
    )
    .await;
    let first = mine.trim_start_matches("/organizations/");
    let second = other.trim_start_matches("/organizations/");
    *scope.write().unwrap() = Some(first.into());
    // Missing cache storage must not turn an invalidating write into an unchecked write.
    db.execute_unprepared("ALTER TABLE dryv_read_cache RENAME TO disabled_cache")
        .await
        .unwrap();
    call(
        router,
        "alice",
        "POST",
        "/organizations",
        r#"{"name":"uncommitted"}"#,
        500,
    )
    .await;
    db.execute_unprepared("ALTER TABLE disabled_cache RENAME TO dryv_read_cache")
        .await
        .unwrap();
    db.execute_unprepared(
        "INSERT INTO dryv_read_cache (identity_hash, operation, answer, expires_at)
         SELECT convert_to(n::text, 'UTF8'), 'probe', '', clock_timestamp() + interval '1 minute'
         FROM generate_series(1,512) AS n",
    )
    .await
    .unwrap();
    let before = log.entries.lock().unwrap().len();
    assert_eq!(active(router, "reader").await.id, first);
    assert_eq!(active(router, "reader").await.id, first);
    assert_eq!(private_count(db).await, 1);
    assert_eq!(log.entries.lock().unwrap().len(), before + 2);
    assert_eq!(
        number(db, "SELECT count(*) AS n FROM dryv_read_cache").await,
        512
    );
    db.execute_unprepared("DELETE FROM dryv_read_cache WHERE operation = 'probe'")
        .await
        .unwrap();
    // Same policy values and input, distinct verified caller.
    assert_eq!(active(router, "colleague").await.id, first);
    assert_eq!(private_count(db).await, 2);
    // Same caller and input, different verified tenant.
    *scope.write().unwrap() = Some(second.into());
    assert_eq!(active(router, "reader").await.id, second);
    assert_eq!(private_count(db).await, 3);
    for bad in [None, Some("  ".into()), Some("bad-uuid".into())] {
        *scope.write().unwrap() = bad;
        call(router, "reader", "GET", "/active", "", 403).await;
    }
    call(router, "anonymous", "GET", "/active", "", 403).await;
    assert_eq!(private_count(db).await, 3);
    *scope.write().unwrap() = Some(first.into());
    // The public entry survives an identity change, but expires at its real TTL.
    let created = kinds(db, router, "anonymous").await;
    assert_eq!(kinds(db, router, "alice").await, created);
    tokio::time::sleep(Duration::from_millis(2100)).await;
    assert_ne!(kinds(db, router, "alice").await, created);
    // A hit for one input must not satisfy a different input or cache a scoped failure.
    call(router, "alice", "GET", mine, "", 200).await;
    call(router, "alice", "GET", other, "", 403).await;
    assert_eq!(number(db, "SELECT count(*) AS n FROM dryv_read_cache WHERE operation = '#/operations/organization.GetOrganization'").await,1);
    // A failed write must leave the cache unchanged.
    call(
        router,
        "alice",
        "PATCH",
        mine,
        r#"{"name":"secret","version":91}"#,
        409,
    )
    .await;
    assert_eq!(private_count(db).await, 3);
}

pub async fn rename(db: &DatabaseConnection, router: &Router, mine: &str) -> Vec<u8> {
    // Hold the cache lock and queue a write followed by a cold fill on another connection.
    let gate = db.begin().await.unwrap();
    gate.execute_unprepared("LOCK TABLE dryv_read_cache IN SHARE ROW EXCLUSIVE MODE")
        .await
        .unwrap();
    let writer = {
        let api = router.clone();
        let path = mine.to_owned();
        tokio::spawn(async move {
            call(
                &api,
                "alice",
                "PATCH",
                &path,
                r#"{"name":"Renamed","version":1}"#,
                200,
            )
            .await
        })
    };
    wait_for(db, 1).await;
    let reader = {
        let api = router.clone();
        tokio::spawn(async move { active(&api, "reader").await })
    };
    wait_for(db, 2).await;
    gate.commit().await.unwrap();
    let changed = writer.await.unwrap();
    assert_eq!(reader.await.unwrap().name, "Renamed");
    changed
}

async fn wait_for(db: &DatabaseConnection, expected: i64) {
    for _ in 0..100 {
        if number(db, "SELECT count(*) AS n FROM pg_locks WHERE relation = 'dryv_read_cache'::regclass AND NOT granted").await == expected {
            return;
        }
        tokio::time::sleep(Duration::from_millis(30)).await;
    }
    panic!("Expected {expected} waiting cache users");
}

pub async fn invalidated(db: &DatabaseConnection, router: &Router) {
    // The sole remaining entry is a fresh fill after the writer, across all subjects and tenants.
    assert_eq!(
        number(db, "SELECT count(*) AS n FROM dryv_read_cache").await,
        1
    );
    assert_eq!(active(router, "reader").await.name, "Renamed");
}

pub async fn targets(
    db: &DatabaseConnection,
    router: &Router,
    scope: &RwLock<Option<String>>,
    mine: &str,
    other: &str,
) {
    let created = call(
        router,
        "bob",
        "POST",
        "/organizations",
        r#"{"name":"Team"}"#,
        201,
    )
    .await;
    let third: OrganizationWorkspaceView = serde_json::from_slice(&created).unwrap();
    let other_id = other.trim_start_matches("/organizations/");
    db.execute_raw(Statement::from_sql_and_values(
        DbBackend::Postgres,
        "INSERT INTO organization.memberships (id, created_at, organization_id, account_id, role)
         VALUES (gen_random_uuid(), now(), $1::text::uuid, $2::text::uuid, 'viewer')",
        [other_id.to_owned().into(), ALICE.to_owned().into()],
    ))
    .await
    .unwrap();
    assert_eq!(crate::list(router, "alice").await.len(), 2);
    for path in [mine, other, mine, other] {
        let body = call(router, "alice", "GET", path, "", 200).await;
        let selected: OrganizationWorkspace = serde_json::from_slice(&body).unwrap();
        assert_eq!(selected.id, path.trim_start_matches("/organizations/"));
    }
    // The same owner is only a viewer on the second workspace and has no role in the third.
    call(
        router,
        "alice",
        "PATCH",
        other,
        r#"{"name":"Wrong","version":1}"#,
        403,
    )
    .await;
    call(router, "alice", "DELETE", other, "", 403).await;
    call(
        router,
        "alice",
        "GET",
        &format!("/organizations/{}", third.id),
        "",
        403,
    )
    .await;
    call(router, "alice", "GET", "/organizations/bad-uuid", "", 422).await;
    let cached = "SELECT count(*) AS n FROM dryv_read_cache WHERE operation = '#/operations/organization.GetOrganization'";
    assert_eq!(number(db, cached).await, 2);
    // Same verified actor, owner role and input, narrower independently trusted scope.
    // A cached response cannot replace the scope, and SQL must still constrain both writes.
    *scope.write().unwrap() = Some(other_id.to_owned());
    call(router, "restricted", "GET", mine, "", 404).await;
    call(
        router,
        "restricted",
        "PATCH",
        mine,
        r#"{"name":"Wrong","version":2}"#,
        409,
    )
    .await;
    call(router, "restricted", "DELETE", mine, "", 404).await;
    *scope.write().unwrap() = Some(mine.trim_start_matches("/organizations/").to_owned());

    // Queue a warm read behind a membership revocation without any cache invalidation.
    // The reader must take its membership snapshot only after obtaining the cache lock.
    let gate = db.begin().await.unwrap();
    gate.execute_unprepared("LOCK TABLE dryv_read_cache IN SHARE ROW EXCLUSIVE MODE")
        .await
        .unwrap();
    let reader = {
        let api = router.clone();
        let path = other.to_owned();
        tokio::spawn(async move { call(&api, "alice", "GET", &path, "", 403).await })
    };
    wait_for(db, 1).await;
    gate.execute_raw(Statement::from_sql_and_values(
        DbBackend::Postgres,
        "UPDATE organization.memberships SET deleted_at = now()
         WHERE organization_id = $1::text::uuid AND account_id = $2::text::uuid",
        [other_id.to_owned().into(), ALICE.to_owned().into()],
    ))
    .await
    .unwrap();
    gate.commit().await.unwrap();
    reader.await.unwrap();
    call(router, "alice", "GET", other, "", 403).await;
    call(router, "alice", "GET", mine, "", 200).await;
    assert_eq!(number(db, cached).await, 2);
    println!("One caller selected two memberships independently. A third, insufficient role and revoked cached membership were refused.");
}

pub async fn finished(db: &DatabaseConnection, log: &Log) {
    assert_eq!(
        number(db, "SELECT count(*) AS n FROM dryv_read_cache").await,
        0
    );
    let entries = log.entries.lock().unwrap();
    let contains = |actor: Option<&str>, outcome| {
        entries
            .values()
            .any(|row| row.actor.as_deref() == actor && row.outcome == outcome)
    };
    assert!(contains(None, Outcome::Denied));
    assert!(contains(Some("first"), Outcome::Denied));
    assert!(contains(Some(BOB), Outcome::Denied));
    assert!(contains(Some(ALICE), Outcome::Failed));
    assert!(contains(Some(ALICE), Outcome::Succeeded));
    for entry in entries.values() {
        let Entry {
            operation,
            actor,
            request_id,
            time,
            outcome,
        } = entry;
        assert!(operation.starts_with("#/operations/organization."));
        assert!(matches!(
            actor.as_deref(),
            None | Some(ALICE | BOB | "first" | "second")
        ));
        assert!(*time > 0);
        assert_ne!(*outcome, Outcome::Pending);
        assert_eq!(request_id.len(), 36);
        let data = serde_json::to_string(entry).unwrap();
        for secret in [
            "secret",
            "client-id-is-untrusted",
            "sensitive-invalid-data",
            "Team",
            "Renamed",
            "Bearer",
            "Wrong",
            "Stale",
        ] {
            assert!(!data.contains(secret));
        }
    }
    println!("Audit and cache passed. {} sanitized outcomes, two readers, two tenants, expiry and concurrent invalidation.", entries.len());
}

/// Queue the protected update after its policy read, then attempt to revoke that role.
pub async fn revoke_during_write(db: &DatabaseConnection, router: &Router, mine: &str) {
    let gate = db.begin().await.unwrap();
    gate.execute_unprepared("LOCK TABLE organization.organizations IN SHARE MODE")
        .await
        .unwrap();
    let api = router.clone();
    let path = mine.to_owned();
    let writer = tokio::spawn(async move {
        call(
            &api,
            "alice",
            "PATCH",
            &path,
            r#"{"name":"Committed","version":2}"#,
            200,
        )
        .await
    });
    // A relation lock wait here means policy evaluation has completed and the UPDATE is pending.
    wait_for_lock(db, "SELECT count(*) AS n FROM pg_locks WHERE relation = 'organization.organizations'::regclass AND NOT granted AND mode = 'RowExclusiveLock'").await;
    let role = |sql: &str| {
        Statement::from_sql_and_values(
            DbBackend::Postgres,
            sql,
            [
                mine.trim_start_matches("/organizations/").to_owned().into(),
                ALICE.to_owned().into(),
            ],
        )
    };
    let downgrade = role(
        "UPDATE organization.memberships SET role = 'viewer'
        WHERE organization_id = $1::text::uuid AND account_id = $2::text::uuid AND role = 'owner'",
    );
    let other = db.clone();
    let revoker = tokio::spawn(async move { other.execute_raw(downgrade).await.unwrap() });
    wait_for_lock(db, "SELECT count(*) AS n FROM pg_stat_activity
        WHERE datname = current_database() AND query LIKE 'UPDATE organization.memberships SET role%'
          AND cardinality(pg_blocking_pids(pid)) > 0").await;
    assert!(!revoker.is_finished());
    gate.commit().await.unwrap();
    let updated: OrganizationWorkspaceView =
        serde_json::from_slice(&writer.await.unwrap()).unwrap();
    assert_eq!(updated.version, 3);
    assert_eq!(revoker.await.unwrap().rows_affected(), 1);
    call(
        router,
        "alice",
        "PATCH",
        mine,
        r#"{"name":"Forbidden","version":3}"#,
        403,
    )
    .await;
    let visible: OrganizationWorkspace =
        serde_json::from_slice(&call(router, "alice", "GET", mine, "", 200).await).unwrap();
    assert_eq!(visible.name, "Committed");
    assert_eq!(visible.version, 3);
    let restore = role(
        "UPDATE organization.memberships SET role = 'owner'
        WHERE organization_id = $1::text::uuid AND account_id = $2::text::uuid AND role = 'viewer'",
    );
    assert_eq!(db.execute_raw(restore).await.unwrap().rows_affected(), 1);
    println!(
        "Role change blocked until the authorized update committed. A second update was denied."
    );
}

async fn wait_for_lock(db: &DatabaseConnection, sql: &'static str) {
    tokio::time::timeout(Duration::from_secs(8), async {
        while number(db, sql).await == 0 {
            tokio::time::sleep(Duration::from_millis(20)).await;
        }
    })
    .await
    .unwrap_or_else(|_| panic!("No lock wait observed for {sql}"));
}
