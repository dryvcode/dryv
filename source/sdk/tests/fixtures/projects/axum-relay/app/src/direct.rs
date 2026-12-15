//! An ordinary provider route must never skip approval, even when its other policies pass.
use axum::{
    body::Body,
    http::{request::Parts, Request},
};
use std::sync::Arc;
use tower::ServiceExt;
use worker_api::{
    models::WorkerDraft,
    routers::{build_worker_jobs_router, WorkerJobsService},
    security::{Caller, Guard, RateLimit, Requirements},
    ApiError,
};

struct Worker;

#[async_trait::async_trait]
impl Guard for Worker {
    async fn authenticate(&self, _: &Parts) -> Result<Caller, ApiError> {
        Ok(Caller {
            subject: "alice".into(),
        })
    }
    async fn authorize(
        &self,
        _: &'static str,
        _: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        Ok(())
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
impl WorkerJobsService for Worker {
    async fn private(&self) -> Result<(), ApiError> {
        Ok(())
    }
    async fn submit(&self, _: WorkerDraft) -> Result<String, ApiError> {
        panic!("approval was bypassed")
    }
}

#[tokio::test]
async fn direct_http_does_not_bypass_the_provider_approval_check() {
    let router = build_worker_jobs_router(Arc::new(Worker), Arc::new(Worker));
    let ordinary = Request::get("/private").body(Body::empty()).unwrap();
    assert_eq!(
        router.clone().oneshot(ordinary).await.unwrap().status(),
        204
    );
    let approved = Request::post("/private/submit")
        .header("content-type", "application/json")
        .header("x-approved", "yes")
        .body(Body::from(
            r#"{"digest":"approved-digest","description":"demo"}"#,
        ))
        .unwrap();
    assert_eq!(router.oneshot(approved).await.unwrap().status(), 403);
}
