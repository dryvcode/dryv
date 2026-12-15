//! Exercise generated extraction, rate keys, status mapping and cookie boundaries.
use axum::{
    body::{to_bytes, Body},
    http::{header, request::Parts, Request, StatusCode},
    response::Response,
    Router,
};
use live_api::{
    failures::DeclaredFailure,
    models::AppSignedIn,
    routers::{build_app_session_router, AppSessionService},
    security::{Caller, Guard, RateKey, RateLimit, Requirements},
    ApiError,
};
use std::{
    collections::{HashMap, VecDeque},
    sync::{
        atomic::{AtomicU64, AtomicUsize, Ordering::SeqCst},
        Arc, Mutex,
    },
};
use tower::ServiceExt;

const ORIGIN: &str = "https://app.example";
const FOREIGN: &str = "https://elsewhere.example";

// Only the server inserts this extension. A header with the same text has no authority.
#[derive(Clone)]
struct VerifiedPeer(String);

#[derive(Hash, PartialEq, Eq)]
enum Key {
    Address(String),
    Email(String),
}

#[derive(Default)]
struct Login {
    unavailable: Option<RateKey>,
    time: AtomicU64,
    hits: Mutex<HashMap<Key, VecDeque<u64>>>,
    dispatched: AtomicUsize,
}

#[async_trait::async_trait]
impl Guard for Login {
    fn allows_origin(&self, origin: &str) -> bool {
        origin == ORIGIN
    }

    async fn authenticate(&self, parts: &Parts) -> Result<Caller, ApiError> {
        assert!(!parts.headers.contains_key(header::AUTHORIZATION));
        if parts
            .headers
            .get(header::COOKIE)
            .is_some_and(|cookie| cookie == "session=test-token")
        {
            Ok(Caller {
                subject: "verified".into(),
            })
        } else {
            Err(ApiError::denied())
        }
    }
    async fn authorize(
        &self,
        _: &'static str,
        _: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        Err(ApiError::denied())
    }

    async fn trusted(
        &self,
        name: &'static str,
        caller: Option<&Caller>,
        parts: &Parts,
    ) -> Result<String, ApiError> {
        assert_eq!(name, "client_address");
        assert!(caller.is_none());
        parts
            .extensions
            .get::<VerifiedPeer>()
            .map(|peer| peer.0.clone())
            .ok_or_else(ApiError::denied)
    }

    async fn limit(
        &self,
        limit: RateLimit,
        value: &str,
        _: Option<&Caller>,
        requirements: &'static Requirements,
        request: &Parts,
    ) -> Result<(), ApiError> {
        assert_eq!(requirements.operation, "#/operations/app.SignIn");
        assert_eq!(limit.window_seconds, 900);
        let key = match limit.key {
            RateKey::Trusted("client_address") => {
                assert_eq!(limit.limit, 100);
                Key::Address(value.to_owned())
            }
            RateKey::Input("email") => {
                assert_eq!(limit.limit, 10);
                let address: String =
                    serde_json::from_str(value).map_err(|_| ApiError::denied())?;
                let email = address.trim().to_lowercase();
                if email.is_empty() {
                    return Err(ApiError::denied());
                }
                Key::Email(email)
            }
            _ => return Err(ApiError::denied()),
        };
        if self.unavailable == Some(limit.key) {
            return Err(ApiError::internal());
        }
        // Count and admit under the same lock. A deterministic clock proves expiry.
        let mut all = self.hits.lock().unwrap();
        let hits = all.entry(key).or_default();
        let now = self.time.load(SeqCst);
        while hits
            .front()
            .is_some_and(|time| now - time >= limit.window_seconds)
        {
            hits.pop_front();
        }
        if hits.len() as u64 >= limit.limit {
            let remaining = limit.window_seconds - (now - hits[0]);
            live_api::security::retry_after(request, remaining)?;
            return Err(DeclaredFailure::AppRateLimited.into());
        }
        hits.push_back(now);
        Ok(())
    }
}

#[async_trait::async_trait]
impl AppSessionService for Login {
    async fn sign_in(&self, email: String, password: String) -> Result<AppSignedIn, ApiError> {
        assert!(email.contains('@'));
        assert_eq!(password, "sample");
        self.dispatched.fetch_add(1, SeqCst);
        Ok(AppSignedIn {
            session: Some("test-token".into()),
        })
    }
    async fn sign_out(&self) -> Result<(), ApiError> {
        Ok(())
    }
}

fn app() -> (Router, Arc<Login>) {
    let login = Arc::new(Login::default());
    (
        build_app_session_router(login.clone(), login.clone()),
        login,
    )
}

#[derive(serde::Serialize)]
struct Credentials<'a> {
    email: &'a str,
    password: &'a str,
}

async fn attempt(api: &Router, email: &str, peer: Option<&str>, origins: &[&str]) -> Response {
    let mut request = Request::post("/auth/sign-in")
        .header(header::CONTENT_TYPE, "application/json")
        .header("x-forwarded-for", format!("untrusted-{email}"));
    if let Some(address) = peer {
        request = request.extension(VerifiedPeer(address.to_owned()));
    }
    for origin in origins {
        request = request.header(header::ORIGIN, *origin);
    }
    let body = serde_json::to_vec(&Credentials {
        email,
        password: "sample",
    })
    .unwrap();
    api.clone()
        .oneshot(request.body(Body::from(body)).unwrap())
        .await
        .unwrap()
}

async fn limited(response: Response, delay: &str) {
    assert_eq!(response.status(), StatusCode::TOO_MANY_REQUESTS);
    assert_eq!(
        response
            .headers()
            .get(header::RETRY_AFTER)
            .and_then(|value| value.to_str().ok()),
        Some(delay)
    );
    assert!(!response.headers().contains_key(header::SET_COOKIE));
    #[derive(serde::Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Refusal {
        code: String,
        message: String,
    }
    let bytes = to_bytes(response.into_body(), 1024).await.unwrap();
    let refusal = serde_json::from_slice::<Refusal>(&bytes).unwrap();
    assert_eq!(refusal.code, "RATE_LIMITED");
    assert_eq!(refusal.message, "RATE_LIMITED");
}

#[tokio::test]
async fn eleventh_attempt_for_one_email_is_denied_across_peer_addresses() {
    let (api, login) = app();
    for index in 1..=10 {
        let address = format!("192.0.2.{index}");
        let email = if index % 2 == 0 {
            "Test@example.org"
        } else {
            "TEST@EXAMPLE.ORG"
        };
        assert_eq!(
            attempt(&api, email, Some(&address), &[]).await.status(),
            200
        );
    }
    login.time.store(899, SeqCst);
    limited(
        attempt(&api, "test@example.org", Some("192.0.2.11"), &[]).await,
        "1",
    )
    .await;
    assert_eq!(login.dispatched.load(SeqCst), 10);
    login.time.store(900, SeqCst);
    assert_eq!(
        attempt(&api, "test@example.org", Some("192.0.2.11"), &[])
            .await
            .status(),
        200
    );
}

#[tokio::test]
async fn address_limit_applies_across_emails_before_input_keys() {
    let (api, login) = app();
    for index in 1..=100 {
        let email = format!("user{index}@example.org");
        assert_eq!(
            attempt(&api, &email, Some("192.0.2.1"), &[]).await.status(),
            200
        );
    }
    limited(
        attempt(&api, "new@example.org", Some("192.0.2.1"), &[]).await,
        "900",
    )
    .await;
    assert_eq!(login.dispatched.load(SeqCst), 100);
    assert!(!login
        .hits
        .lock()
        .unwrap()
        .contains_key(&Key::Email("new@example.org".into())));
    assert_eq!(
        attempt(&api, "new@example.org", Some("192.0.2.2"), &[])
            .await
            .status(),
        200
    );
}

#[tokio::test]
async fn missing_or_empty_trusted_values_fail_closed_even_with_forwarding_headers() {
    let (api, login) = app();
    for peer in [None, Some(""), Some("  ")] {
        assert_eq!(
            attempt(&api, "test@example.org", peer, &[]).await.status(),
            403
        );
    }
    assert!(login.hits.lock().unwrap().is_empty());
    assert_eq!(login.dispatched.load(SeqCst), 0);
}

#[tokio::test]
async fn a_counter_outage_at_either_stage_prevents_dispatch() {
    for key in [RateKey::Trusted("client_address"), RateKey::Input("email")] {
        let login = Arc::new(Login {
            unavailable: Some(key),
            ..Login::default()
        });
        let api = build_app_session_router(login.clone(), login.clone());
        let response = attempt(&api, "test@example.org", Some("192.0.2.1"), &[]).await;
        assert_eq!(response.status(), StatusCode::INTERNAL_SERVER_ERROR);
        assert!(!response.headers().contains_key(header::RETRY_AFTER));
        assert!(!response.headers().contains_key(header::SET_COOKIE));
        assert_eq!(login.dispatched.load(SeqCst), 0);
    }
}

#[tokio::test]
async fn only_allowed_browser_origins_receive_session_cookies() {
    let (api, login) = app();
    let response = attempt(&api, "test@example.org", Some("192.0.2.1"), &[ORIGIN]).await;
    assert_eq!(response.status(), 200);
    assert!(!response.headers().contains_key(header::RETRY_AFTER));
    assert_eq!(
        response.headers()[header::SET_COOKIE],
        "session=test-token; Path=/; HttpOnly; Secure; SameSite=Strict"
    );
    let bytes = to_bytes(response.into_body(), 1024).await.unwrap();
    assert_eq!(bytes.as_ref(), b"{}");
    for origins in [&[FOREIGN][..], &[ORIGIN, FOREIGN]] {
        assert_eq!(
            attempt(&api, "test@example.org", Some("192.0.2.1"), origins)
                .await
                .status(),
            403
        );
    }
    assert_eq!(login.dispatched.load(SeqCst), 1);
}

#[tokio::test]
async fn cookie_mutation_requires_origin_and_filters_other_credentials() {
    let (api, _) = app();
    for (origin, expected) in [(None, 403), (Some(FOREIGN), 403), (Some(ORIGIN), 204)] {
        let mut req = Request::post("/auth/sign-out")
            .header(header::AUTHORIZATION, "Bearer untrusted")
            .header(header::COOKIE, "ignore=bogus; session=test-token");
        if let Some(value) = origin {
            req = req.header(header::ORIGIN, value);
        }
        let res = api
            .clone()
            .oneshot(req.body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(res.status(), expected);
        if expected == 204 {
            assert!(res.headers()[header::SET_COOKIE]
                .to_str()
                .unwrap()
                .contains("Max-Age=0"));
        }
    }
}

#[tokio::test]
async fn malformed_input_is_counted_only_against_the_trusted_limit() {
    let (api, login) = app();
    let request = Request::post("/auth/sign-in")
        .header(header::CONTENT_TYPE, "application/json")
        .extension(VerifiedPeer("192.0.2.3".into()))
        .body(Body::from("not JSON"))
        .unwrap();
    let response = api.clone().oneshot(request).await.unwrap();
    assert_eq!(response.status(), 400);
    assert_eq!(login.dispatched.load(SeqCst), 0);
    let counters = login.hits.lock().unwrap();
    assert_eq!(counters.len(), 1);
    assert_eq!(counters[&Key::Address("192.0.2.3".into())].len(), 1);
}
