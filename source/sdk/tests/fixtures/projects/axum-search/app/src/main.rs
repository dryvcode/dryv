//! Verify generated HTTP results against an independent, fixed corpus on PostgreSQL.
mod sources;
use axum::{
    body::{to_bytes, Body},
    http::{request::Parts, Request, StatusCode},
    Router,
};
use sea_orm::{ConnectionTrait, Database};
use search_api::{
    models::CatalogPage,
    persistence::{Caller, DatabaseService},
    policies::{CatalogMemberContext, PolicyEvaluator, PolicyRequest},
    routers::build_catalog_discovery_router,
    security::{Guard, RateLimit, Requirements},
    ApiError,
};
use std::{sync::Arc, time::Instant};
use tower::ServiceExt;

#[derive(Clone)]
struct Access;

#[async_trait::async_trait]
impl PolicyEvaluator for Access {
    async fn catalog_member(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<CatalogMemberContext, ApiError> {
        member(request.caller)
    }
}
static REVOKED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static CLOCK: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
struct Rank;
impl search_api::persistence::SearchRanking for Rank {
    fn choose(&self, _: &str, term: &str) -> search_api::persistence::Ranking {
        use search_api::persistence::Ranking;
        if term.contains(' ') {
            Ranking::Frequency
        } else {
            Ranking::CoverDensity
        }
    }
}
fn member(caller: Option<&Caller>) -> Result<CatalogMemberContext, ApiError> {
    if REVOKED.load(std::sync::atomic::Ordering::SeqCst) {
        return Err(ApiError::denied());
    }
    match caller.map(|c| c.subject.as_str()) {
        Some("alice") => Ok(CatalogMemberContext {
            tenant: "east".into(),
            clock: sources::clock(),
        }),
        Some("bob") => Ok(CatalogMemberContext {
            tenant: "west".into(),
            clock: CLOCK
                .fetch_add(1, std::sync::atomic::Ordering::SeqCst)
                .to_string(),
        }),
        _ => Err(ApiError::denied()),
    }
}

#[async_trait::async_trait]
impl Guard for Access {
    async fn authenticate(&self, request: &Parts) -> Result<Caller, ApiError> {
        let token = request
            .headers
            .get("authorization")
            .and_then(|h| h.to_str().ok());
        let subject = match token {
            Some("Bearer a") => "alice",
            Some("Bearer b") => "bob",
            _ => return Err(ApiError::denied()),
        };
        Ok(Caller::new(subject))
    }
    async fn authorize(
        &self,
        policy: &'static str,
        caller: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        if policy != "#/policies/catalog.Member" {
            return Err(ApiError::denied());
        }
        member(caller).map(|_| ())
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

async fn get(app: &Router, token: &str, query: &str) -> Result<CatalogPage, StatusCode> {
    let request = Request::builder()
        .uri(format!("/search?{query}"))
        .header("authorization", format!("Bearer {token}"))
        .body(Body::empty())
        .unwrap();
    let response = app.clone().oneshot(request).await.unwrap();
    let status = response.status();
    let body = to_bytes(response.into_body(), 1_000_000).await.unwrap();
    if status != StatusCode::OK {
        if status.is_server_error() {
            panic!("search failed: {status} {}", String::from_utf8_lossy(&body));
        }
        return Err(status);
    }
    Ok(serde_json::from_slice(&body).unwrap())
}

fn ids(page: &CatalogPage) -> Vec<i64> {
    page.items.iter().map(|item| item.id).collect()
}

#[tokio::main]
async fn main() {
    let mut db = Database::connect(std::env::var("DATABASE_URL").unwrap())
        .await
        .unwrap();
    db.execute_unprepared(search_api::persistence::CACHE_TABLE)
        .await
        .unwrap();
    db.set_metric_callback(|_| {
        sources::QUERIES.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    });
    use search_api::{models::CatalogSort, routers::CatalogDiscoveryService};
    let service =
        Arc::new(DatabaseService::new(db.clone(), Access).with_search_ranking(Arc::new(Rank)));
    let app = build_catalog_discovery_router(service.clone(), Arc::new(Access));
    db.execute_unprepared(include_str!("corpus.sql"))
        .await
        .unwrap();
    assert_eq!(
        get(&app, "a", "q=lake&sort=relevance&limit=2&unauthorized=1")
            .await
            .unwrap_err(),
        StatusCode::BAD_REQUEST
    );
    // The worker consumes the same service and continues the HTTP traversal.
    let query = "q=lake&sort=relevance&limit=2";
    let initial = get(&app, "a", query).await.unwrap();
    let resume = || {
        service.search(
            Some(Caller::new("alice")),
            Some("lake".to_owned()),
            None,
            None,
            2,
            initial.after.clone(),
            CatalogSort::Relevance,
        )
    };
    REVOKED.store(true, std::sync::atomic::Ordering::SeqCst);
    assert!(resume().await.is_err());
    assert!(get(&app, "a", query).await.is_err());
    REVOKED.store(false, std::sync::atomic::Ordering::SeqCst);
    let next = resume().await.unwrap();
    assert_eq!(ids(&next), [3, 4]);
    // A client may excerpt only the visible projection.
    let snippets = initial
        .items
        .iter()
        .chain(&next.items)
        .map(|hit| hit.display_name.chars().take(6).collect::<String>())
        .collect::<Vec<_>>();
    assert_eq!(snippets, ["C lake", "D lake", "B lake", "A lake"]);
    assert!(CLOCK.load(std::sync::atomic::Ordering::SeqCst) > 1);
    for (sort, expected) in [
        ("relevance", [2, 1, 3, 4]),
        ("popularity", [4, 2, 1, 3]),
        ("updated", [1, 3, 2, 4]),
        ("newest", [3, 2, 4, 1]),
        ("stars", [2, 4, 1, 3]),
        ("downloads", [3, 4, 1, 2]),
        ("name", [4, 3, 2, 1]),
    ] {
        let query = format!("q=lake&sort={sort}&limit=2");
        let first = get(&app, "a", &query).await.unwrap();
        let cursor = first.after.as_deref().unwrap();
        let second = get(&app, "a", &format!("{query}&after={cursor}"))
            .await
            .unwrap();
        assert!(second.after.is_none());
        assert_eq!([ids(&first), ids(&second)].concat(), expected, "{sort}");
        for page in [&first, &second] {
            assert_eq!(page.total, 4);
            assert_eq!(
                page.counts
                    .kinds
                    .iter()
                    .map(|b| (b.value.as_str(), b.count))
                    .collect::<Vec<_>>(),
                [("docs", 1), ("packs", 2), ("skills", 1)]
            );
            assert_eq!(
                page.counts
                    .spaces
                    .iter()
                    .map(|b| (b.value.as_str(), b.count))
                    .collect::<Vec<_>>(),
                [("dryv.tools", 2), ("team-2", 1)]
            );
        }
        assert!(get(&app, "b", &format!("{query}&after={cursor}"))
            .await
            .is_err());
        assert!(
            get(&app, "a", &format!("{query}&kind=packs&after={cursor}"))
                .await
                .is_err()
        );
    }
    let base = "sort=relevance&limit=20";
    for (query, expected) in [
        ("q=lake&kind=packs", vec![2, 4]),
        ("namespace=dryv.tools", vec![2, 3]),
        ("namespace=team-2", vec![4]),
        ("q=%40ridge-labs", vec![9]),
        ("kind=namespaces", vec![9]),
        ("q=ma%C3%B1ana", vec![1]),
        ("q=%22lake%22&kind=skills", vec![3]),
        ("q=unknown%27%20OR%201%3D1--", vec![]),
        ("q=%20", vec![1, 2, 3, 4, 9]),
    ] {
        let page = get(&app, "a", &format!("{base}&{query}")).await.unwrap();
        assert_eq!(ids(&page), expected, "{query}");
        assert_eq!(page.total, expected.len() as i64);
        assert_eq!(
            page.counts.kinds.iter().map(|b| b.count).sum::<i64>(),
            page.total
        );
    }
    assert!(get(&app, "unknown", base).await.is_err());
    assert_eq!(ids(&get(&app, "b", base).await.unwrap()), [8]);
    db.execute_unprepared("UPDATE catalog.items SET visible=false WHERE id=2")
        .await
        .unwrap();
    let page = get(&app, "a", &format!("{base}&q=lake")).await.unwrap();
    assert_eq!(ids(&page), [1, 3, 4]);
    assert_eq!(page.total, 3);
    assert_eq!(page.counts.spaces[0].count, 1);
    db.execute_unprepared(include_str!("volume.sql"))
        .await
        .unwrap();
    db.execute_unprepared("VACUUM ANALYZE catalog.items")
        .await
        .unwrap();
    let mut times = Vec::new();
    for _ in 0..12 {
        let start = Instant::now();
        let page = get(&app, "a", &format!("{base}&q=quartz")).await.unwrap();
        times.push(start.elapsed().as_micros());
        assert_eq!(page.total, 100);
        assert_eq!(page.items.len(), 20);
        assert_eq!(page.counts.kinds[0].count, 100);
    }
    times.sort();
    sources::exercise(db).await;
    println!("All seven sorts, totals, scoped counts, keysets, changed visibility and Unicode passed. 20,000 added records, 100 matches, 12 local HTTP calls, median {} us, max {} us.",(times[5]+times[6])/2,times[11]);
}
