//! Gateway and provider have independent sources of identity and authorization.
#![cfg(test)]
mod direct;

use axum::http::{request::Parts, Request};
use relay_api::{
    models::WorkerDraft,
    relay::{worker_submit, Call, Gateway, Identity, Provider, Route},
    security::Caller,
    ApiError,
};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering::SeqCst};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Case {
    Approved,
    Anonymous,
    BlankTenant,
    NoDevice,
    NoMembership,
    WrongCaller,
    WrongTenant,
    WrongTarget,
    WrongProvider,
    ProviderRefused,
    NoSession,
    NoRole,
    NoApproval,
}

fn identity() -> Identity {
    Identity {
        caller: "alice".into(),
        tenant: "team".into(),
        target: "device".into(),
    }
}

struct Edge(Case);

#[async_trait::async_trait]
impl Gateway for Edge {
    async fn authenticate(
        &self,
        route: &'static Route,
        request: &Parts,
    ) -> Result<Identity, ApiError> {
        assert_eq!(route.application, "#/applications/provider");
        assert_eq!(route.operation, "#/operations/worker.Submit");
        assert_eq!(route.tags, &["publish", "reviewed"]);
        assert!(request.extensions.get::<Caller>().is_none());
        if self.0 == Case::Anonymous {
            return Err(ApiError::denied());
        }
        let mut signed = identity();
        if self.0 == Case::BlankTenant {
            signed.tenant.clear();
        }
        Ok(signed)
    }
    async fn permit_worker_submit(
        &self,
        policy: &'static str,
        call: &Call<WorkerDraft>,
    ) -> Result<(), ApiError> {
        assert_eq!(call.identity().target, "device");
        let allowed = match policy {
            "#/policies/edge.Device" => self.0 != Case::NoDevice,
            "#/policies/edge.Member" => self.0 != Case::NoMembership,
            _ => panic!("the gateway must only check gateway policies"),
        };
        allowed.then_some(()).ok_or_else(ApiError::denied)
    }
}

struct Worker {
    case: Case,
    visits: AtomicUsize,
    approval: AtomicBool,
    now: AtomicUsize,
    executions: AtomicUsize,
}

impl Worker {
    fn new(case: Case) -> Self {
        Self {
            case,
            visits: 0.into(),
            now: 9.into(),
            approval: (case != Case::NoApproval).into(),
            executions: 0.into(),
        }
    }
}

#[async_trait::async_trait]
impl Provider for Worker {
    fn application(&self) -> &'static str {
        if self.case == Case::WrongProvider {
            "#/applications/different"
        } else {
            "#/applications/provider"
        }
    }

    async fn verify_worker_submit(&self, _: &Call<WorkerDraft>) -> Result<Identity, ApiError> {
        self.visits.fetch_add(1, SeqCst);
        let mut session = identity();
        match self.case {
            Case::WrongCaller => session.caller = "bob".into(),
            Case::WrongTenant => session.tenant = "other".into(),
            Case::WrongTarget => session.target = "elsewhere".into(),
            Case::ProviderRefused => return Err(ApiError::denied()),
            _ => {}
        }
        Ok(session)
    }

    async fn permit_worker_submit(
        &self,
        policy: &'static str,
        call: &Call<WorkerDraft>,
    ) -> Result<(), ApiError> {
        assert!(call.identity() == &identity());
        let allowed = match policy {
            "#/policies/worker.SignedIn" => self.case != Case::NoSession,
            "#/policies/worker.Operator" => self.case != Case::NoRole,
            "#/policies/worker.Admin" => false,
            _ => panic!("the target must only check target policies"),
        };
        allowed.then_some(()).ok_or_else(ApiError::denied)
    }

    async fn consume_worker_submit_approval(
        &self,
        call: &Call<WorkerDraft>,
    ) -> Result<(), ApiError> {
        assert_eq!(
            call.route().approval,
            &[&["digest"][..], &["description"][..]]
        );
        if call.route().operation != "#/operations/worker.Submit"
            || call.identity() != &identity()
            || call.input().digest != "approved-digest"
            || call.input().description != " Δ\n  exact "
            || self.now.load(SeqCst) as u64 >= call.route().approval_ttl_seconds.unwrap()
            || !self.approval.swap(false, SeqCst)
        {
            return Err(ApiError::denied());
        }
        Ok(())
    }

    async fn execute_worker_submit(&self, call: Call<WorkerDraft>) -> Result<String, ApiError> {
        assert!(call.identity() == &identity());
        assert_eq!(call.input().digest, "approved-digest");
        assert!(!self.approval.load(SeqCst));
        self.executions.fetch_add(1, SeqCst);
        Ok(call.into_input().description)
    }
}

async fn request(worker: &Worker, digest: &str) -> Result<String, ApiError> {
    attempt(worker, digest, " Δ\n  exact ").await
}
async fn attempt(worker: &Worker, digest: &str, description: &str) -> Result<String, ApiError> {
    let (mut parts, _) = Request::post("/private/submit")
        .header("x-forwarded-caller", "bob")
        .header("x-tenant", "other")
        .header("x-target", "https://untrusted.invalid")
        .header("x-approved", "yes")
        .body(())
        .unwrap()
        .into_parts();
    parts.extensions.insert(Caller::new("bob"));
    let draft = WorkerDraft {
        digest: digest.to_owned(),
        description: description.into(),
    };
    worker_submit(&Edge(worker.case), worker, parts, draft).await
}

#[tokio::test]
async fn gateway_rejections_and_wrong_application_never_reach_the_provider() {
    for case in [
        Case::Anonymous,
        Case::BlankTenant,
        Case::NoDevice,
        Case::NoMembership,
        Case::WrongProvider,
    ] {
        let worker = Worker::new(case);
        assert!(
            request(&worker, "approved-digest").await.is_err(),
            "{case:?}"
        );
        assert_eq!(worker.visits.load(SeqCst), 0);
        assert_eq!(worker.executions.load(SeqCst), 0);
    }
}

#[tokio::test]
async fn provider_rejections_do_not_spend_the_approval() {
    for case in [
        Case::WrongCaller,
        Case::WrongTenant,
        Case::WrongTarget,
        Case::ProviderRefused,
        Case::NoSession,
        Case::NoRole,
    ] {
        let worker = Worker::new(case);
        assert!(
            request(&worker, "approved-digest").await.is_err(),
            "{case:?}"
        );
        assert_eq!(worker.visits.load(SeqCst), 1);
        assert!(worker.approval.load(SeqCst));
        assert_eq!(worker.executions.load(SeqCst), 0);
    }
}

#[tokio::test]
async fn provider_must_consume_approval_bound_to_the_exact_input() {
    let unapproved = Worker::new(Case::NoApproval);
    assert!(request(&unapproved, "approved-digest").await.is_err());
    assert_eq!(unapproved.executions.load(SeqCst), 0);
    let worker = Worker::new(Case::Approved);
    assert!(request(&worker, "different-digest").await.is_err());
    assert_eq!(worker.executions.load(SeqCst), 0);
    let output = request(&worker, "approved-digest").await.unwrap();
    assert_eq!(output, " Δ\n  exact ");
    assert!(request(&worker, "approved-digest").await.is_err());
    assert_eq!(worker.executions.load(SeqCst), 1);
}

#[tokio::test]
async fn both_fields_must_match_before_expiry_and_only_one_concurrent_call_can_win() {
    let expired = Worker::new(Case::Approved);
    for time in [10, 11] {
        expired.now.store(time, SeqCst);
        assert!(request(&expired, "approved-digest").await.is_err());
        assert!(expired.approval.load(SeqCst));
        assert_eq!(expired.executions.load(SeqCst), 0);
    }
    let worker = Worker::new(Case::Approved);
    assert!(attempt(&worker, "approved-digest", " Δ\n  exact")
        .await
        .is_err());
    assert!(worker.approval.load(SeqCst));
    let barrier = std::sync::Barrier::new(2);
    let winners = std::thread::scope(|scope| {
        let call = || {
            let rt = tokio::runtime::Builder::new_current_thread()
                .build()
                .unwrap();
            barrier.wait();
            rt.block_on(request(&worker, "approved-digest")).is_ok() as u8
        };
        let a = scope.spawn(call);
        let b = scope.spawn(call);
        a.join().unwrap() + b.join().unwrap()
    });
    assert_eq!(winners, 1);
    assert_eq!(worker.executions.load(SeqCst), 1);
}
