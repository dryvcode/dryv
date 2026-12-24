mod delivery;
mod evolution;
mod races;
mod seed;
use axum::{
    body::{to_bytes, Body},
    http::{request::Parts, Request},
};
use sea_orm::{ConnectionTrait, Database};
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
        assert!(matches!(request.target, PolicyTarget::ShelfRegister { .. } | PolicyTarget::ShelfRanked { .. }));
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

#[derive(Default)]
struct Sink(std::sync::atomic::AtomicUsize);

#[async_trait::async_trait]
impl shelf_api::persistence::EventPublisher for Sink {
    async fn publish(&self, event: &str, _: shelf_api::persistence::Wire) -> Result<(), shelf_api::persistence::DeliveryError> {
        assert_eq!(event, "#/events/shelf.Discarded");
        self.0.fetch_add(1, Ordering::SeqCst);
        Ok(())
    }
}

struct Adapters {
    lifetime_seconds: i64,
}

#[async_trait::async_trait]
impl ShelfLibraryServiceExtensions for Adapters {
    async fn issue_delivery_shelf_prepare(
        &self,
        ctx: Execution<'_>,
        input: ShelfLabel,
    ) -> Result<shelf_api::models::ShelfPrepared, ApiError> {
        if input.code == "refuse" {
            return Err(shelf_api::failures::DeclaredFailure::ShelfRefused.into());
        }
        let now = ctx.transaction_time().await?.unix_timestamp();
        Ok(shelf_api::models::ShelfPrepared {
            secret: format!("private-{}", input.code),
            expires: if input.code == "broken" {
                -1
            } else {
                now + self.lifetime_seconds
            },
        })
    }

    async fn provider_check(&self, ctx: Execution<'_>, input: &ShelfLabel) -> Result<(), ApiError> {
        if input.code == "rollback" {
            assert_eq!(shelf_worker::remove(ctx.transaction, "a").await.unwrap(), 1);
            return Err(ApiError::denied());
        }
        Ok(())
    }

    fn rank_ranked(&self, rows: &[shelf_api::models::ShelfCandidate]) -> Result<Vec<i64>, ApiError> {
        assert!(rows.iter().all(|row| row.code != "a"));
        if self.lifetime_seconds == 0 { return Ok(vec![1; rows.len() + 1]); }
        Ok(rows.iter().map(|row| i64::from(row.code == "rank-first")).collect())
    }

    async fn query_lookup(
        &self,
        ctx: Execution<'_>,
        input: &ShelfLabel,
    ) -> Result<Vec<ShelfResult>, ApiError> {
        if input.code == "mismatch" {
            return Ok(vec![ShelfResult {
                code: "unrequested".into(),
            }]);
        }
        if input.code == "oversized" {
            return Ok((0..11)
                .map(|_| ShelfResult {
                    code: input.code.clone(),
                })
                .collect());
        }
        Ok(shelf_worker::lookup(ctx.transaction, &input.code)
            .await
            .unwrap()
            .into_iter()
            .map(|code| ShelfResult { code })
            .collect())
    }

    async fn service_redeem(
        &self,
        ctx: Execution<'_>,
        input: &ShelfLabel,
    ) -> Result<ShelfResult, ApiError> {
        use sea_orm::{sea_query::Expr, ColumnTrait, EntityTrait, QueryFilter};
        use shelf_entities::shelf::delivery::{Column, Entity};
        let now = ctx.transaction_time().await?.unix_timestamp();
        let changed = Entity::update_many()
            .col_expr(Column::State, Expr::value("redeemed"))
            .filter(Column::Code.eq(&input.code))
            .filter(Column::State.eq("delivered"))
            .filter(Column::Expires.gt(now))
            .exec(ctx.transaction)
            .await
            .map_err(|_| ApiError::internal())?;
        if changed.rows_affected != 1 {
            return Err(shelf_api::failures::DeclaredFailure::ShelfRefused.into());
        }
        Ok(ShelfResult {
            code: input.code.clone(),
        })
    }

    async fn service_default_label(&self, _: Execution<'_>) -> Result<ShelfResult, ApiError> {
        Ok(ShelfResult { code: "default".into() })
    }

    async fn service_pick(
        &self,
        _: Execution<'_>,
        input: &shelf_api::routers::PickArguments,
    ) -> Result<ShelfResult, ApiError> {
        Ok(ShelfResult { code: input.codes.join("-") })
    }

    async fn service_suggest(
        &self,
        _: Execution<'_>,
        input: &shelf_api::routers::SuggestArguments,
    ) -> Result<ShelfResult, ApiError> {
        Ok(ShelfResult { code: input.code.clone().unwrap_or_else(|| "absent".into()) })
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
    if let Ok(phase) = std::env::var("MIGRATION_PHASE") {
        return evolution::exercise(&db, &phase).await;
    }
    if let Some(mode) = std::env::args().nth(1) {
        return delivery::worker(&db, &mode, &std::env::args().nth(2).unwrap()).await;
    }
    seed::catalog(&db).await;
    assert_eq!(shelf_worker::lookup(&db, "a").await.unwrap(), ["a"]);
    assert!(shelf_worker::lookup(&db, "x' OR TRUE")
        .await
        .unwrap()
        .is_empty());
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
            shelf_entities::results::ShelfRanked {
                rating: "5".into(),
                fallback: Some("alternate".into()),
                branch: "west".into(),
                label: None
            },
            shelf_entities::results::ShelfRanked {
                rating: "2".into(),
                fallback: Some("alternate".into()),
                branch: "east".into(),
                label: Some("catalog".into())
            },
            shelf_entities::results::ShelfRanked {
                rating: "1".into(),
                fallback: None,
                branch: "east".into(),
                label: Some("catalog".into())
            },
            shelf_entities::results::ShelfRanked {
                rating: "4".into(),
                fallback: None,
                branch: "north".into(),
                label: None
            },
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
    let sink = Arc::new(Sink::default());
    db.execute_unprepared(shelf_api::persistence::EVENT_TABLE).await.unwrap();
    let service = Arc::new(
        DatabaseService::new(db.clone(), policies.clone()).with_extensions(Adapters {
            lifetime_seconds: 600,
        }).with_events(sink.clone()),
    );
    let batch_key = |code: &str| ShelfLabel { code: code.into() };
    let batch = |keys: &[&str]| shelf_api::models::ShelfKeys {
        keys: keys.iter().map(|x|x.to_string()).collect(),
    };
    for key in ["batch1","batch2"] {
        service.register(None, batch_key(key)).await.unwrap();
    }
    for bad in [vec![],vec!["batch1","batch1"],vec!["batch1","missing"],vec!["batch1","batch2","other","third"]] {
        assert!(service.remove_batch(None, batch(&bad)).await.is_err());
        assert_eq!(service.browse(None, batch_key("batch1")).await.unwrap().len(),1);
    }
    service.remove_batch(None, batch(&["batch2","batch1"])).await.unwrap();
    for key in ["batch1","batch2"] {
        assert!(service.browse(None, batch_key(key)).await.unwrap().is_empty());
    }
    let disposable = || ShelfLabel { code: "discardable".into() };
    let (first, duplicate) = tokio::join!(
        service.register(None, disposable()),
        service.register(None, disposable())
    );
    first.unwrap();
    duplicate.unwrap();
    service.discard(None, disposable()).await.unwrap();
    service.discard(None, disposable()).await.unwrap();
    assert_eq!(sink.0.load(Ordering::SeqCst), 1);
    assert!(service.browse(None, disposable()).await.unwrap().is_empty());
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
    assert_eq!(
        serde_json::to_value(shelf_worker::report(&service).await.unwrap()).unwrap(),
        reports
    );
    policies.0.store(true, Ordering::SeqCst);
    assert!(shelf_worker::report(&service).await.is_err());
    policies.0.store(false, Ordering::SeqCst);
    assert!(service
        .lookup(
            None,
            ShelfLabel {
                code: "oversized".into()
            }
        )
        .await
        .is_err());
    assert!(service
        .lookup(
            None,
            ShelfLabel {
                code: "mismatch".into()
            }
        )
        .await
        .is_err());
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

    assert_eq!(service.default_label(None).await.unwrap().code, "default");
    assert_eq!(service.suggest(None, None).await.unwrap().code, "absent");
    assert_eq!(service.suggest(None, Some("".into())).await.unwrap().code, "");
    let router = build_shelf_library_router(service.clone(), Arc::new(policies.clone()));
    for (path, expected) in [
        ("/suggest", "absent"), ("/suggest?q=", ""), ("/suggest?q=a%2Bb", "a+b"),
        ("/default-label", "default"),
    ] {
        let request = Request::get(path).body(Body::empty()).unwrap();
        let response = router.clone().oneshot(request).await.unwrap();
        assert_eq!(response.status(), 200);
        let body = to_bytes(response.into_body(), 1024).await.unwrap();
        assert_eq!(serde_json::from_slice::<ShelfResult>(&body).unwrap().code, expected);
    }
    let oversized = Request::get("/pick?c=a&c=b&c=c&c=d").body(Body::empty()).unwrap();
    assert_eq!(router.clone().oneshot(oversized).await.unwrap().status(), 422);
    for path in ["/pick", "/pick?codes=a", "/suggest?q=a&q=b", "/suggest?code=a"] {
        let request = Request::get(path).body(Body::empty()).unwrap();
        assert_eq!(router.clone().oneshot(request).await.unwrap().status(),400, "{path}");
    }
    for query in ["code=a&extra=b", "code=a&code=b", "code=a&%65xtra=b", ""] {
        let request = Request::get(format!("/preview?{query}"))
            .body(Body::empty()).unwrap();
        let response = router.clone().oneshot(request).await.unwrap();
        assert_eq!(response.status(), 400, "{query}");
    }
    for path in ["browse", "check/a", "lookup", "preview"] {
        let request = if path == "preview" {
            Request::get("/preview?code=a").body(Body::empty()).unwrap()
        } else {
            Request::post(format!("/{path}"))
            .header("content-type", "application/json")
            .body(Body::from(r#"{"code":"a"}"#))
            .unwrap()
        };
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
    let saved = shelf_entities::shelf::book::Entity::find_by_id("b".to_owned())
        .one(&db)
        .await
        .unwrap()
        .unwrap();
    assert_eq!(saved.notes, "issued");
    for code in ["rank-last", "rank-first"] {
        service.register(None, ShelfLabel { code: code.into() }).await.unwrap();
    }
    let malicious = DatabaseService::new(db.clone(), policies.clone()).with_extensions(Adapters { lifetime_seconds: 0 });
    assert!(malicious.ranked(None).await.is_err());
    let ordered = service.ranked(None).await.unwrap();
    assert_eq!(ordered.iter().map(|row| row.code.as_str()).collect::<Vec<_>>(), ["rank-first", "b", "rank-last"]);
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let client = shelf_client::Client::new(format!("http://{}", listener.local_addr().unwrap()));
    let server = tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
    use shelf_client::shelf::catalog::library::{browse, check, lookup, preview};
    use shelf_client::shelf::catalog::library::{pick, PickInput};
    let chosen = pick(&client, PickInput {codes:vec!["b".into(),"a".into(),"b".into()]}).await.unwrap();
    assert_eq!(chosen.code,"b-a-b");
    assert!(pick(&client, PickInput {codes:vec!["a".into();4]}).await.is_err());
    let ranked = shelf_client::shelf::catalog::library::ranked(&client).await.unwrap();
    assert_eq!(ranked.iter().map(|row| row.code.as_str()).collect::<Vec<_>>(), ["rank-first", "b", "rank-last"]);
    let wire = |code: &str| shelf_client::models::ShelfLabel { code: code.into() };
    use sea_orm::EntityTrait;
    use shelf_client::shelf::catalog::library::issue_delivery;
    use shelf_entities::shelf::delivery::Entity as Deliveries;
    let start = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_secs() as i64;
    let receipt = issue_delivery(&client, wire("new")).await.unwrap();
    assert_eq!(receipt.code, "new");
    assert!(receipt.expires >= start + 600);
    let stored = Deliveries::find_by_id("new".to_owned())
        .one(&db)
        .await
        .unwrap()
        .unwrap();
    assert_eq!(stored.secret, "private-new");
    assert_eq!(stored.expires, receipt.expires);
    assert_eq!(
        issue_delivery(&client, wire("refuse"))
            .await
            .unwrap_err()
            .status
            .unwrap()
            .as_u16(),
        409
    );
    for code in ["broken", "new"] {
        assert!(issue_delivery(&client, wire(code)).await.is_err());
    }
    policies.0.store(true, Ordering::SeqCst);
    assert!(issue_delivery(&client, wire("forbidden")).await.is_err());
    policies.0.store(false, Ordering::SeqCst);
    assert_eq!(Deliveries::find().all(&db).await.unwrap(), [stored]);
    println!("Typed participant, database expiry, denial, invalid result, declared refusal and write conflict passed.");
    delivery::verify(&db, &client).await;
    let client_reports = shelf_client::shelf::catalog::library::stats(&client).await.unwrap();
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
    assert!(shelf_client::shelf::catalog::library::stats(&client).await.is_err());
    policies.0.store(false, Ordering::SeqCst);
    // Measure only these reads. The disposable PostgreSQL fixture preloads
    // pg_stat_statements so this also catches unbounded child transfer.
    seed::volume(&db).await;
    db.execute_unprepared("CREATE EXTENSION pg_stat_statements; SELECT pg_stat_statements_reset()")
        .await
        .unwrap();
    let large = shelf_client::shelf::catalog::library::stats(&client).await.unwrap();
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
