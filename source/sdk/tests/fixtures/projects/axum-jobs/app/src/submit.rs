use axum::{
    body::{to_bytes, Body},
    http::{header, request::Parts, Request},
    Router,
};
use jobs_api::{
    jobs::{Accepted, Jobs},
    models::TasksDocument,
    routers::{build_tasks_export_router, TasksExportService},
    security::{Caller, Guard, RateLimit, Requirements},
    ApiError,
};
use std::sync::Arc;
use tower::ServiceExt;

struct Service;

#[async_trait::async_trait]
impl Guard for Service {
    async fn authenticate(&self, request: &Parts) -> Result<Caller, ApiError> {
        assert!(request.extensions.get::<Caller>().is_none());
        let subject = match request
            .headers
            .get(header::AUTHORIZATION)
            .and_then(|value| value.to_str().ok())
        {
            Some("Bearer alice") => "alice",
            Some("Bearer bob") => "bob",
            _ => return Err(ApiError::denied()),
        };
        Ok(Caller {
            subject: subject.into(),
        })
    }
    async fn authorize(
        &self,
        policy: &'static str,
        caller: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        assert_eq!(policy, "#/policies/tasks.Member");
        (caller.unwrap().subject == "alice")
            .then_some(())
            .ok_or_else(ApiError::denied)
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

#[async_trait::async_trait]
impl TasksExportService for Service {
    async fn export_files(&self, _: String) -> Result<Vec<TasksDocument>, ApiError> {
        panic!("no synchronous job dispatch")
    }
}

pub fn router(jobs: Arc<Jobs>) -> Router {
    build_tasks_export_router(Arc::new(Service), Arc::new(Service), jobs)
}

pub async fn request(router: &Router, actor: &str, status: u16) -> Option<Accepted> {
    let mut request = Request::post("/exports")
        .header(header::AUTHORIZATION, format!("Bearer {actor}"))
        .header(header::CONTENT_TYPE, "application/json")
        .header("x-submitter", "bob")
        .body(Body::from(r#"{"secret":"never expose"}"#))
        .unwrap();
    request.extensions_mut().insert(Caller {
        subject: "bob".into(),
    });
    let response = router.clone().oneshot(request).await.unwrap();
    assert_eq!(response.status().as_u16(), status);
    if status != 202 {
        return None;
    }
    assert_eq!(response.headers()[header::CACHE_CONTROL], "no-store");
    let bytes = to_bytes(response.into_body(), 512).await.unwrap();
    assert!(!std::str::from_utf8(&bytes)
        .unwrap()
        .contains("never expose"));
    Some(serde_json::from_slice(&bytes).unwrap())
}
