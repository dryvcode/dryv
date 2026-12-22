use owned_api::persistence::{Caller, DatabaseService};
use owned_api::policies::{
    AppOrgContext, AppUserContext, PolicyEvaluator, PolicyRequest, PolicyTarget,
};
use owned_api::routers::AppTasksService;
use owned_api::ApiError;
use sea_orm::{ConnectionTrait, Database};

use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Default)]
struct Policies {
    revoked: AtomicBool,
}
#[async_trait::async_trait]
impl PolicyEvaluator for Policies {
    async fn app_org(&self, request: PolicyRequest<'_>) -> Result<AppOrgContext, ApiError> {
        match request.caller.and_then(|c| c.subject.strip_prefix("o:")) {
            Some(id) => Ok(AppOrgContext { org_id: id.into() }),
            None => Err(ApiError::denied()),
        }
    }
    async fn app_user(&self, request: PolicyRequest<'_>) -> Result<AppUserContext, ApiError> {
        // A sensitive path field, even if explicitly allowed in a URL, is absent
        // from this typed target. The empty pattern fails to compile if it leaks.
        if let PolicyTarget::AppDeleteTask {} = request.target {
            assert!(request.caller.is_some());
        }
        if self.revoked.load(Ordering::SeqCst) {
            return Err(ApiError::denied());
        }
        match request.caller.and_then(|c| c.subject.strip_prefix("u:")) {
            Some(id) => Ok(AppUserContext { user_id: id.into() }),
            None => Err(ApiError::denied()),
        }
    }
}
const A: &str = "00000000-0000-0000-0000-00000000000a";
const B: &str = "00000000-0000-0000-0000-00000000000b";
const C: &str = "00000000-0000-0000-0000-00000000000c";
const PA: &str = "10000000-0000-0000-0000-00000000000a";
const PC: &str = "10000000-0000-0000-0000-00000000000c";
const TA: &str = "20000000-0000-0000-0000-00000000000a";
const TC: &str = "20000000-0000-0000-0000-00000000000c";
const NEW: &str = "20000000-0000-0000-0000-000000000001";

fn who(kind: &str, id: &str) -> Option<Caller> {
    Some(Caller::new(format!("{kind}:{id}")))
}
#[tokio::main]
async fn main() {
    let mut client = owned_client::Client::new("http://127.0.0.1");
    client.insert_header(
        reqwest::header::HeaderName::from_static("idempotency-key"),
        reqwest::header::HeaderValue::from_static("default"),
    );
    for invalid in ["", " ", "one,two", "one\r\ntwo"] {
        assert!(client
            .request_with_key(reqwest::Method::POST, "/", invalid)
            .is_err());
    }
    let request = client
        .request_with_key(reqwest::Method::POST, "/", "first")
        .unwrap()
        .build()
        .unwrap();
    let keys: Vec<_> = request
        .headers()
        .get_all("Idempotency-Key")
        .iter()
        .collect();
    assert_eq!(keys, ["first"]);
    let database = Database::connect(std::env::var("DATABASE_URL").unwrap())
        .await
        .unwrap();
    database
        .execute_unprepared(&format!(
            r#"create table projects (id uuid primary key, "userId" uuid, "orgId" uuid, title text not null);
               create table tasks (id uuid primary key, "projectId" uuid not null references projects(id), title text not null);
               insert into projects values ('{PA}', '{A}', null, 'a'), ('{PC}', null, '{C}', 'c');
               insert into tasks values ('{TA}', '{PA}', 'mine'), ('{TC}', '{PC}', 'org');"#
        ))
        .await
        .unwrap();
    let service = DatabaseService::new(database.clone(), Policies::default());
    database
        .execute_unprepared(owned_api::persistence::REPLAY_TABLE)
        .await
        .unwrap();
    // Race two identical creates. The primary key makes any repeated write fail.
    let create = || {
        service.create_task(
            "retry".into(),
            who("u", A),
            NEW.into(),
            PA.into(),
            "once".into(),
        )
    };
    let (one, two) = tokio::join!(create(), create());
    one.unwrap();
    two.unwrap();
    // A stored answer cannot substitute for the caller's current permission.
    service.policies.revoked.store(true, Ordering::SeqCst);
    assert_eq!(create().await.unwrap_err().status.as_u16(), 403);
    service.policies.revoked.store(false, Ordering::SeqCst);
    create().await.unwrap();
    let conflict = service
        .create_task(
            "retry".into(),
            who("u", A),
            NEW.into(),
            PA.into(),
            "changed".into(),
        )
        .await
        .unwrap_err();
    assert_eq!(conflict.status.as_u16(), 409);

    // Same key, distinct caller. A cached success must not bypass the scoped insert.
    let cross = service
        .create_task(
            "retry".into(),
            who("u", B),
            NEW.into(),
            PA.into(),
            "once".into(),
        )
        .await
        .unwrap_err();
    assert_eq!(cross.status.as_u16(), 404);
    service.delete_task(who("u", A), NEW.into()).await.unwrap();
    create().await.unwrap();
    assert_eq!(
        service
            .get_task(who("u", A), NEW.into())
            .await
            .unwrap_err()
            .status
            .as_u16(),
        404
    );
    database
        .execute_unprepared("UPDATE dryv_replays SET expires_at = now() - interval '1 second'")
        .await
        .unwrap();
    create().await.unwrap();
    service.get_task(who("u", A), NEW.into()).await.unwrap();
    println!("concurrent duplicates, caller isolation, conflict and expiry passed");

    // Same key and operation, different trusted tenants.
    service
        .update_task(who("o", C), TC.into(), "new".into())
        .await
        .unwrap();
    service
        .update_task(who("o", C), TC.into(), "new".into())
        .await
        .unwrap();
    assert_eq!(
        service
            .update_task(who("o", B), TC.into(), "new".into())
            .await
            .unwrap_err()
            .status
            .as_u16(),
        404
    );
    assert_eq!(
        service
            .update_task(who("o", C), TC.into(), "other".into())
            .await
            .unwrap_err()
            .status
            .as_u16(),
        409
    );
    assert_eq!(
        service
            .get_task(who("u", A), TC.into())
            .await
            .unwrap_err()
            .status
            .as_u16(),
        404
    );
    assert_eq!(
        service
            .delete_task(who("u", B), TA.into())
            .await
            .unwrap_err()
            .status
            .as_u16(),
        404
    );
    assert_eq!(
        service.list_tasks(None).await.unwrap_err().status.as_u16(),
        403
    );
    println!("tenant isolation and ownership through a relation passed");

    // Simulate a failure after the mutation but before saving the receipt.
    database.execute_unprepared("CREATE FUNCTION interrupt() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'interrupted'; END $$;
        CREATE TRIGGER interrupt BEFORE UPDATE ON dryv_replays FOR EACH ROW EXECUTE FUNCTION interrupt()").await.unwrap();
    let retry = || {
        service.create_task(
            "retry".into(),
            who("o", C),
            B.into(),
            PC.into(),
            "after".into(),
        )
    };
    assert!(retry().await.is_err());
    assert_eq!(
        service
            .get_task(who("o", C), B.into())
            .await
            .unwrap_err()
            .status
            .as_u16(),
        404
    );
    database
        .execute_unprepared("DROP TRIGGER interrupt ON dryv_replays")
        .await
        .unwrap();
    retry().await.unwrap();
    service.get_task(who("o", C), B.into()).await.unwrap();
    println!("rollback and retry after interruption passed");
}
