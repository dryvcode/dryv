//! Exercise generated extraction, rate keys, status mapping and cookie boundaries.
use axum::{
    body::{to_bytes, Body},
    http::{header, request::Parts, Request, StatusCode},
    response::Response,
    Router,
};
use live_api::{
    failures::DeclaredFailure,
    models::{AppRedirect, AppSignedIn},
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
    destination: Option<&'static str>,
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
        assert!(parts.extensions.get::<Caller>().is_none());
        match parts
            .headers
            .get(header::COOKIE)
            .and_then(|value| value.to_str().ok())
        {
            Some("session=test-token") => Caller::for_session("verified", "first"),
            Some("session=other-token") => Caller::for_session("other", "second"),
            Some("session=blank") => Ok(Caller::new(" ")),
            Some("session=no-reference") => Caller::for_session("verified", " "),
            _ => Err(ApiError::denied()),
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
    async fn begin_login(&self) -> Result<AppRedirect, ApiError> {
        Ok(AppRedirect {
            redirect_to: "https://provider.example/start".into(),
            session_token: None,
        })
    }

    async fn finish_login(&self) -> Result<AppRedirect, ApiError> {
        Ok(AppRedirect {
            redirect_to: self.destination.unwrap_or("/account").into(),
            session_token: Some(Some("test-token".into())),
        })
    }

    async fn renew_login(&self, verified: Caller) -> Result<AppSignedIn, ApiError> {
        assert_eq!(verified.subject, "verified");
        assert_eq!(verified.session_ref(), Some("first"));
        Ok(AppSignedIn {
            session: Some("replacement".into()),
            device_token: Some(Some("rotated".into())),
            internal_reference: None,
        })
    }

    async fn sign_in(&self, email: String, password: String) -> Result<AppSignedIn, ApiError> {
        assert!(email.contains('@'));
        assert_eq!(password, "sample");
        self.dispatched.fetch_add(1, SeqCst);
        Ok(AppSignedIn {
            session: match email.as_str() {
                "device@example.org" | "none@example.org" => None,
                _ => Some("test-token".into()),
            },
            device_token: match email.as_str() {
                "device@example.org" | "both@example.org" => Some(Some("device-token".into())),
                "invalid@example.org" => Some(Some("unsafe;value".into())),
                "none@example.org" => Some(None),
                _ => None,
            },
            internal_reference: Some("internal-only".into()),
        })
    }
    async fn who_am_i(&self, verified: Caller, caller: String) -> Result<String, ApiError> {
        assert_eq!(caller, "forged");
        self.dispatched.fetch_add(1, SeqCst);
        // Both service calls must be in flight before either finishes.
        tokio::task::yield_now().await;
        assert_eq!(self.dispatched.load(SeqCst), 2);
        let reference = verified.session_ref().unwrap();
        assert!(matches!(
            (verified.subject.as_str(), reference),
            ("verified", "first") | ("other", "second")
        ));
        assert!(!format!("{verified:?}").contains(reference));
        Ok(verified.subject)
    }

    async fn sign_out(&self, verified: Caller) -> Result<(), ApiError> {
        assert_eq!(verified.session_ref(), Some("first"));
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

const SESSION: &str = "session=test-token; Path=/; HttpOnly; Secure; SameSite=Strict";
const DEVICE: &str = "device=device-token; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=3600";
const CLEARED: &str = "previous=; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=0";

fn cookies(response: &Response) -> Vec<&str> {
    response
        .headers()
        .get_all(header::SET_COOKIE)
        .iter()
        .map(|value| value.to_str().unwrap())
        .collect()
}

#[tokio::test]
async fn each_cookie_is_optional_and_separate_from_the_body() {
    for (email, expected) in [
        ("both@example.org", vec![CLEARED, SESSION, DEVICE]),
        ("device@example.org", vec![CLEARED, DEVICE]),
        ("none@example.org", vec![CLEARED]),
        ("session@example.org", vec![CLEARED, SESSION]),
    ] {
        let (api, _) = app();
        let response = attempt(&api, email, Some("192.0.2.1"), &[ORIGIN]).await;
        assert_eq!(response.status(), 200);
        assert_eq!(cookies(&response), expected);
        assert_eq!(
            to_bytes(response.into_body(), 1024).await.unwrap().as_ref(),
            b"{}"
        );
    }
}

#[tokio::test]
async fn invalid_second_cookie_discards_every_header() {
    let (api, _) = app();
    let response = attempt(&api, "invalid@example.org", Some("192.0.2.1"), &[ORIGIN]).await;
    assert_eq!(response.status(), StatusCode::INTERNAL_SERVER_ERROR);
    assert!(cookies(&response).is_empty());
    let bytes = to_bytes(response.into_body(), 1024).await.unwrap();
    let body = String::from_utf8_lossy(&bytes);
    assert!(!body.contains("test-token"));
    assert!(!body.contains("unsafe"));
}

#[tokio::test]
async fn only_allowed_browser_origins_receive_session_cookies() {
    let (api, login) = app();
    let response = attempt(&api, "test@example.org", Some("192.0.2.1"), &[ORIGIN]).await;
    assert_eq!(response.status(), 200);
    assert_eq!(response.headers()[header::CACHE_CONTROL], "no-store");
    assert!(!response.headers().contains_key(header::RETRY_AFTER));
    assert_eq!(cookies(&response), [CLEARED, SESSION]);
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

async fn redirect(api: Router, path: &str) -> Response {
    api.oneshot(Request::get(path).body(Body::empty()).unwrap())
        .await
        .unwrap()
}

#[tokio::test]
async fn redirects_read_typed_output_fields_without_sending_a_body() {
    let (api, _) = app();
    let start = redirect(api.clone(), "/auth/begin").await;
    assert_eq!(start.status(), StatusCode::SEE_OTHER);
    assert_eq!(
        start.headers()[header::LOCATION],
        "https://provider.example/start"
    );
    assert_eq!(start.headers()[header::CACHE_CONTROL], "no-store");
    assert!(!start.headers().contains_key(header::SET_COOKIE));
    assert!(to_bytes(start.into_body(), 1024).await.unwrap().is_empty());

    let finish = redirect(api, "/auth/finish").await;
    assert_eq!(finish.status(), StatusCode::SEE_OTHER);
    assert_eq!(finish.headers()[header::LOCATION], "/account");
    assert_eq!(
        finish.headers()[header::SET_COOKIE],
        "session=test-token; Path=/; HttpOnly; Secure; SameSite=Lax"
    );
    assert!(to_bytes(finish.into_body(), 1024).await.unwrap().is_empty());
}

#[tokio::test]
async fn invalid_header_value_fails_without_issuing_a_cookie() {
    let login = Arc::new(Login {
        destination: Some("/account\r\nX-Injected: yes"),
        ..Login::default()
    });
    let api = build_app_session_router(login.clone(), login);
    let response = redirect(api, "/auth/finish").await;
    assert_eq!(response.status(), StatusCode::INTERNAL_SERVER_ERROR);
    for name in ["location", "set-cookie", "x-injected"] {
        assert!(!response.headers().contains_key(name));
    }
    let bytes = to_bytes(response.into_body(), 1024).await.unwrap();
    let body = String::from_utf8_lossy(&bytes);
    assert!(!body.contains("test-token"));
    assert!(!body.contains("X-Injected"));
}

#[tokio::test]
async fn multiple_cookies_can_consume_a_result_with_no_body() {
    let (api, _) = app();
    let request = Request::post("/auth/renew")
        .header(header::COOKIE, "session=test-token")
        .header(header::ORIGIN, ORIGIN)
        .body(Body::empty())
        .unwrap();
    let response = api.oneshot(request).await.unwrap();
    assert_eq!(response.status(), StatusCode::NO_CONTENT);
    assert_eq!(
        cookies(&response),
        [
            "session=replacement; Path=/; HttpOnly; Secure; SameSite=Lax",
            "device=rotated; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=3600"
        ]
    );
    assert!(to_bytes(response.into_body(), 1024)
        .await
        .unwrap()
        .is_empty());
}

async fn who(api: Router, cookie: Option<&str>) -> Response {
    let mut request = Request::get("/auth/who")
        .extension(Caller::new("injected"))
        .header("X-Caller", "forged");
    if let Some(value) = cookie {
        request = request.header(header::COOKIE, value);
    }
    api.oneshot(request.body(Body::empty()).unwrap())
        .await
        .unwrap()
}

#[tokio::test]
async fn protected_methods_receive_the_correct_caller_for_overlapping_requests() {
    let (api, login) = app();
    for cookie in [None, Some("session=blank"), Some("session=no-reference")] {
        assert_eq!(
            who(api.clone(), cookie).await.status(),
            StatusCode::FORBIDDEN
        );
    }
    assert_eq!(login.dispatched.load(SeqCst), 0);
    let (first, second) = tokio::join!(
        who(api.clone(), Some("session=test-token")),
        who(api, Some("session=other-token")),
    );
    for (response, expected) in [(first, "verified"), (second, "other")] {
        assert_eq!(response.status(), StatusCode::OK);
        let body = to_bytes(response.into_body(), 1024).await.unwrap();
        assert_eq!(serde_json::from_slice::<String>(&body).unwrap(), expected);
    }
}
