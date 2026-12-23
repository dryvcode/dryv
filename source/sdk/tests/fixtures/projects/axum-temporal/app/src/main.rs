//! Check the repository, raw HTTP and shared Rust client against the same independent oracle.
use log_api::{
    persistence::{DatabaseService, PolicyEvaluator, CACHE_TABLE},
    routers::build_log_history_router,
};
use log_client::log::history::{annotate, apply_note, list_entries};
use log_types::models::{LogFilter, LogPage, LogText};
use reqwest::StatusCode;
use sea_orm::{ConnectOptions, ConnectionTrait, Database, DbBackend, Statement};
use serde_json::{json, Value};
use std::sync::Arc;

struct Access;
impl PolicyEvaluator for Access {}

struct LogRevision;

#[async_trait::async_trait]
impl log_api::persistence::PageRevision for LogRevision {
    async fn revision(
        &self,
        tx: &sea_orm::DatabaseTransaction,
        operation: &str,
    ) -> Result<u64, log_api::ApiError> {
        assert!(operation.ends_with("ListEntries"));
        let row = tx
            .query_one_raw(Statement::from_string(
                DbBackend::Postgres,
                "SELECT revision FROM log.revisions",
            ))
            .await
            .unwrap()
            .unwrap();
        let value: i64 = row.try_get("", "revision").unwrap();
        Ok(u64::try_from(value).unwrap())
    }
}

const PLAN: &str = include_str!(concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/generated/api/src/plans/log_list_entries.json"
));

fn id(n: usize) -> String {
    format!("00000000-0000-0000-0000-{n:012}")
}

fn filter(after: Option<LogText>) -> LogFilter {
    LogFilter {
        after,
        limit: None,
        at: None,
    }
}

fn expected_entry(n: usize, precision: &str) -> Value {
    // Literal public values, independent of PostgreSQL and the generated time codecs.
    let (whole, millis, fine, reviewed, checked) = match precision {
        "second" => ("02", "01", "00".to_owned(), "00", "00"),
        "millisecond" => ("02.000", "01.123", "00.777".to_owned(), "00.000", "00.999"),
        "microsecond" => (
            "02.000000",
            "01.123000",
            format!("00.7779{:02}", n.max(2)),
            "00.000098",
            "00.999999",
        ),
        _ => panic!("unexpected precision"),
    };
    let seconds = match n {
        51 => whole,
        50 => millis,
        _ => &fine,
    };
    json!({
        "id": id(n),
        "moment": format!("2025-01-01T00:00:{seconds}Z"),
        "reviewed": (n % 2 == 0).then(|| format!("2025-01-01T00:00:{reviewed}Z")),
        "instrument": {
            "checked": format!("2024-12-31T23:00:{checked}Z"),
            "installed": "2023-07-01",
            "tick": "2025-01-01T00:59:59.000003Z",
        },
        "note": "2025-01-01T03:30:00.000098+03:30"
    })
}

async fn get(url: &str, query: &str) -> Value {
    let response = reqwest::get(format!("{url}/entries?{query}"))
        .await
        .unwrap();
    let status = response.status();
    let body: Value = response.json().await.unwrap();
    assert_eq!(status, StatusCode::OK, "{body}");
    body
}

fn check(page: &Value, expected: &[Value], more: bool) {
    let rows = page["items"].as_array().unwrap();
    assert_eq!(rows.len(), expected.len(), "page size");
    for (row, entry) in rows.iter().zip(expected) {
        assert_eq!(row, entry);
    }
    if more {
        assert!(!page["next"].as_str().unwrap().is_empty());
    } else {
        assert!(page["next"].is_null(), "unexpected final cursor");
    }
}

#[tokio::main]
async fn main() {
    let limit: usize = std::env::args().nth(1).unwrap().parse().unwrap();
    let precision = std::env::args().nth(2).unwrap();
    let mut options = ConnectOptions::new(std::env::var("DATABASE_URL").unwrap());
    options.max_connections(1);
    let db = Database::connect(options).await.unwrap();
    db.execute_unprepared(CACHE_TABLE).await.unwrap();
    db.execute_unprepared(include_str!("corpus.sql"))
        .await
        .unwrap();
    let service = Arc::new(DatabaseService::new(db.clone(), Access));

    // 50 ends between equal instants (1, 2). 37 ends between adjacent microseconds (15, 14).
    let expected: Vec<_> = (3..=51)
        .rev()
        .chain([1, 2])
        .map(|n| expected_entry(n, &precision))
        .collect();
    let (first, last) = expected.split_at(limit);
    let raw: Value = service.execute(PLAN, filter(None), None).await.unwrap();
    let cursor = raw["next"].as_str().unwrap();
    let rest: Value = service
        .execute(PLAN, filter(Some(LogText::new(cursor.into()))), None)
        .await
        .unwrap();
    let mut changed = cursor.to_owned();
    changed.replace_range(..1, if cursor.starts_with('0') { "1" } else { "0" });
    for invalid in [changed, format!("{cursor}00"), String::from("00")] {
        assert!(service
            .execute::<_, Value>(PLAN, filter(Some(LogText::new(invalid))), None)
            .await
            .is_err());
    }
    let mut different = filter(Some(LogText::new(cursor.into())));
    different.at = Some(serde_json::from_value(expected[0]["moment"].clone()).unwrap());
    assert!(service
        .execute::<_, Value>(PLAN, different, None)
        .await
        .is_err());
    let other = log_api::persistence::Caller::new("another-reader");
    assert!(service
        .execute::<_, Value>(PLAN, filter(Some(LogText::new(cursor.into()))), Some(other))
        .await
        .is_err());
    let ids: Vec<_> = [&raw, &rest]
        .into_iter()
        .flat_map(|page| page["items"].as_array().unwrap())
        .map(|row| &row["id"])
        .collect();
    assert_eq!(
        ids,
        expected.iter().map(|row| &row["id"]).collect::<Vec<_>>()
    );
    println!("Repository IDs 51..3, 1, 2. Sample row {}", raw["items"][3]);
    let typed = serde_json::from_value::<LogPage>(raw.clone());
    if let Err(error) = &typed {
        println!("Typed result failed: {error}");
    }

    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    let router = build_log_history_router(service.clone());
    tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
    let client = log_client::Client::new(&url);
    // Force the route to do its own SQL read. The generated client then reads the cached page.
    db.execute_unprepared("TRUNCATE dryv_read_cache")
        .await
        .unwrap();
    for bad in ["0", "101"] {
        let response = reqwest::get(format!("{url}/entries?limit={bad}"))
            .await
            .unwrap();
        assert!(response.status().is_client_error());
    }
    let page = get(&url, "").await;
    check(&page, first, true);
    check(
        &get(&url, &format!("after={}", page["next"].as_str().unwrap())).await,
        last,
        false,
    );
    check(&raw, first, true);
    check(&rest, last, false);
    let decoded = list_entries(&client, filter(None)).await.unwrap();
    assert_eq!(decoded, typed.unwrap());
    let end = list_entries(&client, filter(decoded.next)).await.unwrap();
    assert_eq!(serde_json::to_value(&end.items).unwrap(), json!(last));
    assert!(end.next.is_none());

    let mut query = String::from("limit=7");
    let mut chunks = expected.chunks(7);
    while let Some(chunk) = chunks.next() {
        let page = get(&url, &query).await;
        check(&page, chunk, chunks.len() > 0);
        if let Some(next) = page["next"].as_str() {
            query = format!("limit=7&after={next}");
        }
    }
    let exact = first[0]["moment"].as_str().unwrap();
    check(&get(&url, &format!("at={exact}")).await, &first[..1], false);
    for invalid in [
        "2025-01-01T00:00:02.1234567Z",
        "2025-01-01T00:00:02%2B00:00",
    ] {
        let response = reqwest::get(format!("{url}/entries?at={invalid}"))
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    }

    check(&get(&url, "limit=1").await, &expected[..1], true);
    check(&get(&url, "limit=100").await, &expected, false);
    let absent = exact.replace("2025-01-01", "2025-01-02");
    check(&get(&url, &format!("at={absent}")).await, &[], false);

    // A cursor records a position, not a snapshot across requests. Exchange the first
    // and last timestamps from a different connection and force a fresh continuation.
    if precision == "microsecond" && limit == 50 {
        let writer = Database::connect(std::env::var("DATABASE_URL").unwrap())
            .await
            .unwrap();
        db.execute_unprepared(
            "
            CREATE TABLE log.revisions (revision bigint NOT NULL);
            INSERT INTO log.revisions VALUES (0);
            CREATE FUNCTION log.advance_revision() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN UPDATE log.revisions SET revision=revision+1; RETURN NULL; END $$;
            CREATE TRIGGER changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON log.observations
              FOR EACH STATEMENT EXECUTE FUNCTION log.advance_revision();
            CREATE TRIGGER changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON log.instruments
              FOR EACH STATEMENT EXECUTE FUNCTION log.advance_revision()",
        )
        .await
        .unwrap();
        let guarded =
            DatabaseService::new(db.clone(), Access).with_page_revision(Arc::new(LogRevision));
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let stable = format!("http://{}", listener.local_addr().unwrap());
        let router = build_log_history_router(Arc::new(guarded));
        tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
        let initial = get(&stable, "").await;
        check(&initial, first, true);
        let continuation = format!("after={}", initial["next"].as_str().unwrap());
        check(&get(&stable, &continuation).await, last, false);
        assert_ne!(initial["next"], raw["next"]);
        let exchange = format!(
            "UPDATE log.observations AS a SET observed=b.observed
             FROM log.observations AS b
             WHERE (a.id='{0}' AND b.id='{1}') OR (a.id='{1}' AND b.id='{0}')",
            id(51),
            id(2)
        );
        writer.execute_unprepared(&exchange).await.unwrap();
        // Both pages are still cached. Neither may survive a dataset revision change.
        let stale = reqwest::get(format!("{stable}/entries?{continuation}"))
            .await
            .unwrap();
        assert_eq!(stale.status(), StatusCode::UNPROCESSABLE_ENTITY);
        let issue: Value = stale.json().await.unwrap();
        assert_eq!(issue["code"], "validation_error");
        assert_eq!(issue["issues"][0]["path"], "after");
        assert_eq!(issue["issues"][0]["message"], "Stale continuation. Restart from the first page.");
        let current = get(&stable, "").await;
        assert_eq!(current["items"][0]["id"], id(2));
        writer
            .execute_unprepared("UPDATE log.instruments SET tick=tick")
            .await
            .unwrap();
        let related = reqwest::get(format!(
            "{stable}/entries?after={}",
            current["next"].as_str().unwrap()
        ))
        .await
        .unwrap();
        assert_eq!(related.status(), StatusCode::UNPROCESSABLE_ENTITY);
        let issue: Value = related.json().await.unwrap();
        assert_eq!(issue["code"], "validation_error");
        assert_eq!(issue["issues"][0]["path"], "after");
        println!(
            "Revision-bound pages rejected stale continuations after base and related writes."
        );
        writer
            .execute_unprepared("TRUNCATE dryv_read_cache")
            .await
            .unwrap();
        let mut repeated = expected_entry(51, &precision);
        repeated["moment"] = expected_entry(2, &precision)["moment"].clone();
        check(
            &get(&url, &format!("after={cursor}")).await,
            &[repeated],
            false,
        );
        writer.execute_unprepared(&exchange).await.unwrap();
        writer
            .execute_unprepared("TRUNCATE dryv_read_cache")
            .await
            .unwrap();
        check(&get(&url, &format!("after={cursor}")).await, last, false);
        println!("Live cursor repeated 51 and skipped 2 after sort keys crossed the boundary.");
    }

    // Delete the original ordering anchor and evict both pages to force a fresh keyset comparison.
    let anchor = first.last().unwrap()["id"].as_str().unwrap();
    db.execute_unprepared(&format!(
        "DELETE FROM log.observations WHERE id='{anchor}'; TRUNCATE dryv_read_cache"
    ))
    .await
    .unwrap();
    check(&get(&url, &format!("after={cursor}")).await, last, false);

    // The update changes only text. Read back both stored instants at native precision.
    let expected_write = |n: usize, note: &str| {
        let entry = expected_entry(n, &precision);
        json!({"id":id(n),"instrument":"10000000-0000-0000-0000-000000000001",
            "observed":entry["moment"],"reviewed":entry["reviewed"],"note":note})
    };
    for (path, plan) in [
        (
            "annotations",
            include_str!(concat!(
                env!("CARGO_MANIFEST_DIR"),
                "/generated/api/src/plans/log_annotate.json"
            )),
        ),
        (
            "apply",
            include_str!(concat!(
                env!("CARGO_MANIFEST_DIR"),
                "/generated/api/src/plans/log_apply_note.json"
            )),
        ),
    ] {
        for n in [4, 5] {
            let body = |note: &str| json!({"id":id(n),"note":note});
            let raw: Value = service
                .execute(plan, body("repository"), None)
                .await
                .unwrap();
            assert_eq!(raw, expected_write(n, "repository"));
            let response = reqwest::Client::new()
                .post(format!("{url}/{path}"))
                .json(&body("http"))
                .send()
                .await
                .unwrap();
            assert_eq!(response.status(), StatusCode::OK);
            assert_eq!(
                response.json::<Value>().await.unwrap(),
                expected_write(n, "http")
            );
            let input = serde_json::from_value(body("client")).unwrap();
            let record = if path == "apply" {
                apply_note(&client, input).await.unwrap()
            } else {
                annotate(&client, input).await.unwrap()
            };
            assert_eq!(
                serde_json::to_value(record).unwrap(),
                expected_write(n, "client")
            );
        }
    }
    let actual=db.query_one_raw(Statement::from_string(DbBackend::Postgres,
        "SELECT observed = '2025-01-01T00:00:00.777904Z'::timestamptz AND reviewed = '2025-01-01T00:00:00.000098Z'::timestamptz AND note = 'client' AS intact FROM log.observations WHERE id='00000000-0000-0000-0000-000000000004'"))
        .await.unwrap().unwrap();
    assert!(actual.try_get::<bool>("", "intact").unwrap());
    println!("Write and transaction returning passed for direct execution, HTTP and client. Database precision retained.");

    // Both writes invalidate the read. Refill it from the newly committed state
    // before corrupting the stored value outside the generated service.
    let mut updated = last.to_vec();
    for entry in &mut updated {
        if entry["id"] == id(4) || entry["id"] == id(5) {
            entry["note"] = json!("client");
        }
    }
    check(
        &get(&url, &format!("after={cursor}")).await,
        &updated,
        false,
    );

    // An invalid non-null stored instant must never become a missing value.
    db.execute_unprepared("UPDATE log.observations SET reviewed = 'infinity'")
        .await
        .unwrap();
    for path in ["annotations", "apply"] {
        let rejected = reqwest::Client::new()
            .post(format!("{url}/{path}"))
            .json(&json!({"id":id(4),"note":"must roll back"}))
            .send()
            .await
            .unwrap();
        assert_eq!(rejected.status(), StatusCode::INTERNAL_SERVER_ERROR);
        let survived = db
            .query_one_raw(Statement::from_string(
                DbBackend::Postgres,
                "SELECT note FROM log.observations WHERE id='00000000-0000-0000-0000-000000000004'",
            ))
            .await
            .unwrap()
            .unwrap();
        assert_eq!(survived.try_get::<String>("", "note").unwrap(), "client");
    }
    // A cache hit still decodes the previously rendered page. A fresh read must fail.
    let cached = list_entries(&client, filter(Some(LogText::new(cursor.into()))))
        .await
        .unwrap();
    assert_eq!(serde_json::to_value(cached.items).unwrap(), json!(updated));
    assert!(cached.next.is_none());
    let invalid = reqwest::get(format!("{url}/entries?limit=1"))
        .await
        .unwrap();
    assert_eq!(invalid.status(), StatusCode::INTERNAL_SERVER_ERROR);
    println!(
        "{precision}: HTTP and client {}+{}, limit 7 traversal, cache, deleted anchor and rejection checks passed",
        first.len(), last.len()
    );
}
