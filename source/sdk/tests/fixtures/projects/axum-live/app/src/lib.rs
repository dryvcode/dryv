//! Exercise the actual generated Axum middleware, responses and stream, including disconnection.
#![cfg(test)]

use std::sync::{
    atomic::{AtomicUsize, Ordering::SeqCst},
    Arc,
};

use axum::{
    body::{to_bytes, Body},
    http::{header, request::Parts, Request, StatusCode},
};
use futures_util::stream;
use live_api::{
    live::{build_live_router, Live, Subscription},
    models::AppUpdate,
    security::{Caller, Guard, RateLimit, Requirements},
    ApiError,
};
use tower::ServiceExt;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Scenario {
    Anonymous,
    Refused,
    Neither,
    MissingContext,
    EmptyContext,
    User,
    Org,
    Both,
    Expired,
    Revoked,
    ChangedCaller,
    LostContext,
    ChangedTenant,
    SourceError,
    Reopen,
}

struct Fixture {
    scenario: Scenario,
    checks: AtomicUsize,
    subscriptions: AtomicUsize,
    transient: Option<std::sync::Mutex<std::collections::VecDeque<AppUpdate>>>,
}

#[async_trait::async_trait]
impl Guard for Fixture {
    async fn authenticate(&self, _: &Parts) -> Result<Caller, ApiError> {
        let check = self.checks.fetch_add(1, SeqCst);
        match self.scenario {
            Scenario::Anonymous => Err(ApiError::denied()),
            Scenario::Reopen if check >= 2 => Err(ApiError::denied()),
            Scenario::Expired if check == 2 => Err(ApiError::denied()),
            Scenario::ChangedCaller if check == 2 => Ok(Caller::new("other")),
            _ => Ok(Caller::new("me")),
        }
    }

    async fn authorize(
        &self,
        policy: &'static str,
        caller: Option<&Caller>,
        requirements: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        assert!(caller.is_some() && requirements.authenticated);
        assert!(requirements.operation.starts_with("#/events/app."));
        let allowed = match policy {
            "#/policies/app.Reader" => {
                self.scenario != Scenario::Refused
                    && !(self.scenario == Scenario::Revoked && self.checks.load(SeqCst) == 3)
            }
            "#/policies/app.Org" => matches!(self.scenario, Scenario::Org | Scenario::Both),
            "#/policies/app.User" => !matches!(self.scenario, Scenario::Org | Scenario::Neither),
            _ => panic!("unexpected policy"),
        };
        allowed.then_some(()).ok_or_else(ApiError::denied)
    }

    async fn trusted(
        &self,
        _: &'static str,
        _: Option<&Caller>,
        _: &Parts,
    ) -> Result<String, ApiError> {
        panic!("no rate key")
    }

    async fn limit(
        &self,
        _: RateLimit,
        _: &str,
        _: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        panic!("no limits")
    }
}

fn update(tenant: &str, user: Option<&str>, org: Option<&str>) -> AppUpdate {
    AppUpdate {
        tenant: tenant.into(),
        user_id: user.map(String::from),
        org_id: org.map(|name| Some(name.into())),
    }
}

#[async_trait::async_trait]
impl Live for Fixture {
    async fn subscribe_app_changed(&self) -> Result<Subscription<AppUpdate>, ApiError> {
        self.subscriptions.fetch_add(1, SeqCst);
        if let Some(queue) = &self.transient {
            let pending = std::mem::take(&mut *queue.lock().unwrap());
            return Ok(Box::pin(stream::iter(pending.into_iter().map(Ok))));
        }
        let mut explicit_null = update("home", None, None);
        explicit_null.org_id = Some(None);
        let mut candidates = vec![
            Ok(update("home", Some("me"), None)),
            Ok(update("home", Some("me"), Some("second"))),
            Ok(update("other", Some("me"), Some("my-org"))),
            Ok(update("home", None, None)),
            Ok(explicit_null),
            Ok(update("home", Some("other"), Some("my-org"))),
            Ok(update("home", Some("other"), Some("other"))),
        ];
        if self.scenario == Scenario::SourceError {
            candidates.insert(1, Err(ApiError::internal()));
        }
        Ok(Box::pin(stream::iter(candidates)))
    }

    async fn subscribe_app_announced(&self) -> Result<Subscription<()>, ApiError> {
        self.subscriptions.fetch_add(1, SeqCst);
        Ok(Box::pin(stream::iter([Ok(()), Ok(()), Ok(())])))
    }

    async fn app_changed_reader_tenant(&self, _: &Caller, _: &Parts) -> Result<String, ApiError> {
        match self.scenario {
            Scenario::MissingContext => Err(ApiError::denied()),
            Scenario::EmptyContext => Ok(String::new()),
            Scenario::LostContext if self.checks.load(SeqCst) == 3 => Err(ApiError::denied()),
            Scenario::ChangedTenant if self.checks.load(SeqCst) >= 3 => Ok("other".into()),
            _ => Ok("home".into()),
        }
    }

    async fn app_changed_user_id(&self, caller: &Caller, _: &Parts) -> Result<String, ApiError> {
        assert_ne!(self.scenario, Scenario::Org, "the user policy was refused");
        Ok(caller.subject.clone())
    }

    async fn app_changed_org_id(&self, _: &Caller, _: &Parts) -> Result<String, ApiError> {
        assert!(
            matches!(self.scenario, Scenario::Org | Scenario::Both),
            "the org policy was refused"
        );
        Ok("my-org".into())
    }
}

async fn request(path: &str, scenario: Scenario, expected: StatusCode) -> (String, usize) {
    let fixture = Arc::new(Fixture {
        scenario,
        checks: 0.into(),
        subscriptions: 0.into(),
        transient: None,
    });
    let mut request = Request::get(path).body(Body::empty()).unwrap();
    request.extensions_mut().insert(Caller::new("untrusted"));
    let response = build_live_router(fixture.clone())
        .oneshot(request)
        .await
        .unwrap();
    assert_eq!(response.status(), expected, "{scenario:?}");
    assert_eq!(
        fixture.subscriptions.load(SeqCst),
        usize::from(expected == StatusCode::OK)
    );
    if expected == StatusCode::OK {
        assert_eq!(
            response.headers()[header::CONTENT_TYPE],
            "text/event-stream"
        );
        assert_eq!(response.headers()[header::CACHE_CONTROL], "no-store");
    }
    let body = to_bytes(response.into_body(), 4096).await.unwrap();
    (
        String::from_utf8(body.to_vec()).unwrap(),
        fixture.checks.load(SeqCst),
    )
}

const CHANGES: &str = "/events/changes";
const ANNOUNCEMENTS: &str = "/events/announcements";

#[tokio::test]
async fn refuses_before_subscribing() {
    for scenario in [
        Scenario::Anonymous,
        Scenario::Refused,
        Scenario::Neither,
        Scenario::MissingContext,
        Scenario::EmptyContext,
    ] {
        request(CHANGES, scenario, StatusCode::FORBIDDEN).await;
    }
    request(ANNOUNCEMENTS, Scenario::Refused, StatusCode::FORBIDDEN).await;
    request("/events/internal", Scenario::User, StatusCode::NOT_FOUND).await;
}

#[tokio::test]
async fn requires_tenant_and_at_least_one_granted_owner_match() {
    for (scenario, expected) in [(Scenario::User, 2), (Scenario::Org, 1), (Scenario::Both, 3)] {
        let (body, checks) = request(CHANGES, scenario, StatusCode::OK).await;
        assert_eq!(checks, 8, "connect and every candidate");
        assert_eq!(
            body.matches("data: ").count(),
            expected,
            "{scenario:?}: {body}"
        );
        assert_eq!(body.matches(r#""tenant":"home""#).count(), expected);
        assert_eq!(body.contains("my-org"), scenario != Scenario::User);
        assert_eq!(body.contains("second"), scenario != Scenario::Org);
        assert!(!body.contains("null"));
    }
    let (body, _) = request(CHANGES, Scenario::ChangedTenant, StatusCode::OK).await;
    assert!(body.contains(r#""tenant":"other""#));
    assert!(!body.contains("second"));
}

#[tokio::test]
async fn ends_immediately_on_refusal_or_source_failure() {
    for scenario in [
        Scenario::Expired,
        Scenario::Revoked,
        Scenario::ChangedCaller,
        Scenario::LostContext,
        Scenario::SourceError,
    ] {
        let (body, checks) = request(CHANGES, scenario, StatusCode::OK).await;
        assert_eq!(body.matches("data: ").count(), 1, "{scenario:?}");
        assert!(body.contains(r#""userId":"me""#));
        assert_eq!(
            checks,
            if scenario == Scenario::SourceError {
                2
            } else {
                3
            }
        );
    }
}

#[tokio::test]
async fn across_still_requires_current_access_for_each_payloadless_event() {
    let (all, checks) = request(ANNOUNCEMENTS, Scenario::User, StatusCode::OK).await;
    assert_eq!(all.matches("data: null").count(), 3);
    assert_eq!(checks, 4);
    let (one, checks) = request(ANNOUNCEMENTS, Scenario::Revoked, StatusCode::OK).await;
    assert_eq!(one.matches("data: null").count(), 1);
    assert_eq!(checks, 3);
}

#[tokio::test]
async fn disconnect_releases_the_stream_and_reopen_checks_access_again() {
    use futures_util::StreamExt;
    let fixture = Arc::new(Fixture {
        scenario: Scenario::Reopen,
        checks: 0.into(),
        subscriptions: 0.into(),
        transient: None,
    });
    let router = build_live_router(fixture.clone());
    let baseline = Arc::strong_count(&fixture);
    let request = || Request::get(CHANGES).body(Body::empty()).unwrap();
    let response = router.clone().oneshot(request()).await.unwrap();
    assert_eq!(response.status(), StatusCode::OK);
    let mut stream = response.into_body().into_data_stream();
    let first = stream.next().await.unwrap().unwrap();
    assert!(std::str::from_utf8(&first)
        .unwrap()
        .contains(r#""userId":"me""#));
    assert_eq!(fixture.checks.load(SeqCst), 2);
    drop(stream);
    assert_eq!(Arc::strong_count(&fixture), baseline);
    let response = router.oneshot(request()).await.unwrap();
    assert_eq!(response.status(), StatusCode::FORBIDDEN);
    assert_eq!(fixture.subscriptions.load(SeqCst), 1);
    assert_eq!(fixture.checks.load(SeqCst), 3);
}

#[tokio::test]
async fn bounded_source_truncates_and_does_not_replay_after_restart() {
    fn start(scenario: Scenario) -> Arc<Fixture> {
        Arc::new(Fixture {
            scenario,
            checks: 0.into(),
            subscriptions: 0.into(),
            transient: Some(Default::default()),
        })
    }
    fn publish(source: &Fixture, label: &str) {
        let mut queue = source.transient.as_ref().unwrap().lock().unwrap();
        if queue.len() == 2 {
            queue.pop_front();
        }
        queue.push_back(update("home", Some("me"), Some(label)));
    }
    async fn receive(source: &Arc<Fixture>) -> String {
        let response = build_live_router(source.clone())
            .oneshot(Request::get(CHANGES).body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        String::from_utf8(to_bytes(response.into_body(), 4096).await.unwrap().to_vec()).unwrap()
    }
    let source = start(Scenario::User);
    for marker in ["evicted", "kept-one", "kept-two"] {
        publish(&source, marker);
    }
    let response = receive(&source).await;
    assert!(!response.contains("evicted"));
    assert!(response.contains("kept-one") && response.contains("kept-two"));
    assert!(!receive(&source).await.contains("data: "));
    publish(&source, "lost");
    drop(source);
    let fresh = start(Scenario::Revoked);
    publish(&fresh, "visible");
    publish(&fresh, "revoked");
    let result = receive(&fresh).await;
    assert!(result.contains("visible"));
    assert!(!result.contains("lost") && !result.contains("revoked"));
    assert_eq!(fresh.checks.load(SeqCst), 3);
}
