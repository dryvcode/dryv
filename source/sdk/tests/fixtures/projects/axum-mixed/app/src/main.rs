mod races;
use axum::{
    body::{to_bytes, Body},
    http::{request::Parts, Request},
};
use sea_orm::{ConnectionTrait, Database, DbBackend, Statement};
use shelf_api::{
    models::{ShelfLabel, ShelfResult},
    persistence::{Caller, DatabaseService, Execution, PolicyEvaluator},
    policies::{PolicyRequest, PolicyTarget, ShelfAllowedContext, ShelfIssueContext},
    routers::{build_shelf_library_router, ShelfLibraryService, ShelfLibraryServiceExtensions},
    security::{Guard, RateLimit, Requirements},
    ApiError,
};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};
use tower::ServiceExt;

#[derive(Clone, Default)]
struct Policies(Arc<AtomicBool>);

#[async_trait::async_trait]
impl PolicyEvaluator for Policies {
    async fn shelf_allowed(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<ShelfAllowedContext, ApiError> {
        if self.0.load(Ordering::SeqCst)
            || matches!(request.target,PolicyTarget::ShelfCheck {code} if code == "denied")
        {
            assert_eq!(
                shelf_worker::remove(request.transaction, "a")
                    .await
                    .unwrap(),
                1
            );
            return Err(ApiError::denied());
        }
        Ok(ShelfAllowedContext {})
    }
    async fn shelf_issue(&self, request: PolicyRequest<'_>) -> Result<ShelfIssueContext, ApiError> {
        assert!(matches!(request.target, PolicyTarget::ShelfRegister { .. }));
        Ok(ShelfIssueContext {
            stamp: "issued".into(),
        })
    }
}

// The target-dependent decision runs after validation on the repository transaction.
#[async_trait::async_trait]
impl Guard for Policies {
    async fn authenticate(&self, _: &Parts) -> Result<Caller, ApiError> {
        Err(ApiError::denied())
    }
    async fn authorize(
        &self,
        policy: &'static str,
        _: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        match policy {
            "#/policies/shelf.Allowed" | "#/policies/shelf.Issue" => Ok(()),
            _ => Err(ApiError::denied()),
        }
    }
    async fn trusted(
        &self,
        _: &'static str,
        _: Option<&Caller>,
        _: &Parts,
    ) -> Result<String, ApiError> {
        Err(ApiError::denied())
    }
    async fn limit(
        &self,
        _: RateLimit,
        _: &str,
        _: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        Err(ApiError::denied())
    }
}

struct Adapters;

#[async_trait::async_trait]
impl ShelfLibraryServiceExtensions for Adapters {
    async fn provider_check(&self, ctx: Execution<'_>, input: &ShelfLabel) -> Result<(), ApiError> {
        if input.code == "rollback" {
            assert_eq!(shelf_worker::remove(ctx.transaction, "a").await.unwrap(), 1);
            return Err(ApiError::denied());
        }
        Ok(())
    }

    async fn query_lookup(
        &self,
        ctx: Execution<'_>,
        input: &ShelfLabel,
    ) -> Result<Vec<ShelfResult>, ApiError> {
        Ok(shelf_worker::lookup(ctx.transaction, &input.code)
            .await
            .unwrap()
            .into_iter()
            .map(|code| ShelfResult { code })
            .collect())
    }

    async fn service_preview(
        &self,
        _: Execution<'_>,
        input: &ShelfLabel,
    ) -> Result<Vec<ShelfResult>, ApiError> {
        Ok(vec![ShelfResult {
            code: format!("sample-{}", input.code),
        }])
    }
}

#[tokio::main]
async fn main() {
    let db = Database::connect(std::env::var("DATABASE_URL").unwrap())
        .await
        .unwrap();
    db.execute_unprepared("INSERT INTO shelf.books (code, notes) VALUES ('a', 'private')")
        .await
        .unwrap();
    assert_eq!(shelf_worker::lookup(&db, "a").await.unwrap(), ["a"]);
    assert!(shelf_worker::lookup(&db, "x' OR TRUE")
        .await
        .unwrap()
        .is_empty());
    db.execute_unprepared(
        "INSERT INTO shelf.titles (code, branch) VALUES ('same','east'),('same','north'),('same','south'),('same','west');
         INSERT INTO shelf.books (code, notes) VALUES ('catalog', 'not projected');
         UPDATE shelf.titles SET book = 'catalog' WHERE branch = 'east';
         INSERT INTO shelf.ratings (id,title,branch,score,published) VALUES
            ('1','same','east',2,true),('2','same','east',5,true),('3','same','east',97,false),
            ('4','same','north',null,true),('5','same','west',8,true),('6','same','south',9,false)"
    ).await.unwrap();
    assert!(db.execute_unprepared("INSERT INTO shelf.ratings (id,title,branch,score,published) VALUES ('bad','same','missing',10,true)").await.is_err());
    for (id, branch) in [("1", "east"), ("4", "north"), ("5", "west"), ("6", "south")] {
        assert_eq!(
            shelf_worker::title_branch(&db, id)
                .await
                .unwrap()
                .as_deref(),
            Some(branch)
        );
    }
    println!("Generated worker joins retained the branch of each compound reference.");
    let top = std::num::NonZeroU32::new(4).unwrap();
    assert!(shelf_worker::ranked(&db, "same' OR TRUE", top)
        .await
        .unwrap()
        .is_empty());
    let ranked = shelf_worker::ranked(&db, "same", top).await.unwrap();
    assert_eq!(
        ranked,
        vec![
            ("5".into(), "west".into(), None),
            ("2".into(), "east".into(), Some("catalog".into())),
            ("1".into(), "east".into(), Some("catalog".into())),
            ("4".into(), "north".into(), None),
        ]
    );
    assert_eq!(
        shelf_worker::ranked(&db, "same", std::num::NonZeroU32::MIN)
            .await
            .unwrap(),
        ranked[..1]
    );
    println!("Compound join, optional second hop, null-last ranking, visibility and limit passed.");
    races::verify(&db).await;
    let policies = Policies::default();
    let service =
        Arc::new(DatabaseService::new(db.clone(), policies.clone()).with_extensions(Adapters));
    let reports = serde_json::json!([
        {"branch":"east","reviews":2,"available":true,"low":2.0,"high":5.0,"total":7.0,"mean":3.5},
        {"branch":"north","reviews":1,"available":true,"low":null,"high":null,"total":null,"mean":null},
        {"branch":"south","reviews":0,"available":false,"low":null,"high":null,"total":null,"mean":null},
        {"branch":"west","reviews":1,"available":true,"low":8.0,"high":8.0,"total":8.0,"mean":8.0}
    ]);
    assert_eq!(
        serde_json::to_value(service.stats(None).await.unwrap()).unwrap(),
        reports
    );
    let label = || ShelfLabel { code: "a".into() };
    assert!(service
        .check(
            None,
            ShelfLabel {
                code: "denied".into()
            }
        )
        .await
        .is_err());
    assert!(service
        .check(
            None,
            ShelfLabel {
                code: "rollback".into()
            }
        )
        .await
        .is_err());
    let document = include_str!("../../generated/src/plans/shelf_check.json");
    assert!(service
        .execute::<_, Vec<ShelfResult>>(document, label(), None)
        .await
        .is_err());
    policies.0.store(true, Ordering::SeqCst);
    assert!(service.lookup(None, label()).await.is_err());
    assert!(service.preview(None, label()).await.is_err());
    assert!(service
        .register(None, ShelfLabel { code: "b".into() })
        .await
        .is_err());
    assert!(shelf_worker::lookup(&db, "b").await.unwrap().is_empty());
    policies.0.store(false, Ordering::SeqCst);
    assert_eq!(service.browse(None, label()).await.unwrap()[0].code, "a");
    assert_eq!(service.check(None, label()).await.unwrap()[0].code, "a");
    assert_eq!(service.lookup(None, label()).await.unwrap()[0].code, "a");
    assert_eq!(
        service.preview(None, label()).await.unwrap()[0].code,
        "sample-a"
    );

    let router = build_shelf_library_router(service, Arc::new(policies.clone()));
    for path in ["browse", "check/a", "lookup", "preview"] {
        let request = Request::post(format!("/{path}"))
            .header("content-type", "application/json")
            .body(Body::from(r#"{"code":"a"}"#))
            .unwrap();
        let response = router.clone().oneshot(request).await.unwrap();
        assert!(
            response.status().is_success(),
            "{path}: {}",
            response.status()
        );
        let body = to_bytes(response.into_body(), 1024).await.unwrap();
        let expected = if path == "preview" { "sample-a" } else { "a" };
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(&body).unwrap(),
            serde_json::json!([{"code":expected}])
        );
    }
    // Extra input cannot populate the policy slot. A strict decoder may reject it.
    let forged = Request::post("/register")
        .header("content-type", "application/json")
        .body(Body::from(
            r#"{"code":"b","stamp":"forged","notes":"forged"}"#,
        ))
        .unwrap();
    let status = router.clone().oneshot(forged).await.unwrap().status();
    if !status.is_success() {
        assert!(status.is_client_error());
        let valid = Request::post("/register")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"code":"b"}"#))
            .unwrap();
        assert!(router
            .clone()
            .oneshot(valid)
            .await
            .unwrap()
            .status()
            .is_success());
    }
    let saved = db
        .query_one_raw(Statement::from_string(
            DbBackend::Postgres,
            "SELECT notes FROM shelf.books WHERE code='b'",
        ))
        .await
        .unwrap()
        .unwrap();
    assert_eq!(saved.try_get::<String>("", "notes").unwrap(), "issued");
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let client = shelf_client::Client::new(format!("http://{}", listener.local_addr().unwrap()));
    let server = tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
    use shelf_client::shelf::library::{browse, check, lookup, preview};
    let wire = |code: &str| shelf_client::models::ShelfLabel { code: code.into() };
    let client_reports = shelf_client::shelf::library::stats(&client).await.unwrap();
    assert_eq!(serde_json::to_value(client_reports).unwrap(), reports);
    println!("Filtered related aggregates preserve composite keys, null scores and empty groups.");
    let denied = check(&client, wire("denied")).await.unwrap_err();
    assert_eq!(denied.status.unwrap().as_u16(), 403);
    assert_eq!(browse(&client, wire("a")).await.unwrap()[0].code, "a");
    assert_eq!(check(&client, wire("a")).await.unwrap()[0].code, "a");
    assert_eq!(lookup(&client, wire("a")).await.unwrap()[0].code, "a");
    assert_eq!(
        preview(&client, wire("a")).await.unwrap()[0].code,
        "sample-a"
    );
    policies.0.store(true, Ordering::SeqCst);
    assert_eq!(
        lookup(&client, wire("a"))
            .await
            .unwrap_err()
            .status
            .unwrap()
            .as_u16(),
        403
    );
    assert_eq!(
        preview(&client, wire("a"))
            .await
            .unwrap_err()
            .status
            .unwrap()
            .as_u16(),
        403
    );
    assert_eq!(browse(&client, wire("a")).await.unwrap()[0].code, "a");
    // Measure only these reads. The disposable PostgreSQL fixture preloads
    // pg_stat_statements so this also catches unbounded child transfer.
    db.execute_unprepared(
        "CREATE EXTENSION pg_stat_statements;
         INSERT INTO shelf.ratings (id,title,branch,score,published)
         SELECT 'extra'||i,'same','east',1,true FROM generate_series(1,10000) i;
         SELECT pg_stat_statements_reset()",
    )
    .await
    .unwrap();
    let large = shelf_client::shelf::library::stats(&client).await.unwrap();
    let large = serde_json::to_value(large).unwrap();
    assert_eq!(large[0]["reviews"], 10002);
    assert_eq!(large[0]["total"], 10007.0);
    assert_eq!(large[1], reports[1]);
    assert_eq!(large[2], reports[2]);
    assert_eq!(large[3], reports[3]);
    assert_eq!(browse(&client, wire("a")).await.unwrap()[0].code, "a");
    server.abort();
    println!("Worker, four direct service, HTTP and generated client paths passed, including revocation, trusted write context and rollback on provider denial.");
}
