//! Handwritten daemon over stdio. It builds values from the shared types crate only.

use std::sync::Arc;

use fixture_server::runtime::server::{serve_stdio, ServerConfig};
use fixture_server::runtime::{CallContext, RpcResult};
use fixture_server::services::core_service::{ GetUserProfileParams, TouchUserParams};
use fixture_server::{DeclaredFailure, Dispatcher, EmitEvents};
use fixture_types::models::{
    CoreCreatedAt, CoreDisplayName, CoreUserId, CoreUserProfile, CoreUserStatus,
};
use fixture_types::time::OffsetDateTime;

use fixture_server::dispatcher::{Approval, ApprovalAuthority, Approvals};
use std::time::{Duration, Instant};

use fixture_server::dispatcher::{Availability, Caller, CallerAuthority, Grant, Method};
use std::sync::atomic::{AtomicU8, Ordering};

struct Session(Arc<AtomicU8>);
impl CallerAuthority for Session {
    fn resolve(&self) -> RpcResult<Caller> {
        let state = self.0.load(Ordering::SeqCst);
        Ok(Caller {
            subject: (state > 0).then(|| "session-owner".into()),
            grants: match state {
                1 => vec![],
                2 => vec![Grant::Admin],
                _ => vec![Grant::Member],
            },
        })
    }
}

struct Service(Approvals);

impl ApprovalAuthority for Service {
    fn approvals(&self) -> &Approvals {
        &self.0
    }

    fn approval_boundary(&self, _: &'static str, _: &CallContext) -> RpcResult<(String, String)> {
        Ok(("local-owner".into(), "test-checkout".into()))
    }
}

fn profile(id: CoreUserId) -> CoreUserProfile {
    CoreUserProfile {
        id,
        display_name: CoreDisplayName::new("Ada".into()).expect("a valid name"),
        nickname: Some(None),
        status: CoreUserStatus::AdminUser,
        logins: None,
        born: None,
        created_at: CoreCreatedAt::new(OffsetDateTime::UNIX_EPOCH),
    }
}

struct Reports;
struct Users;

impl fixture_server::core::features::CoreReportsService for Reports {
    async fn echo_audit(
        &self,
        params: fixture_server::services::core_service::EchoAuditParams,
        _context: CallContext,
    ) -> RpcResult<fixture_types::models::CoreAudit> {
        Ok(params.audit)
    }

}

impl fixture_server::core::features::CoreUsersService for Users {
    async fn get_user_profile(&self, params: GetUserProfileParams, _context: CallContext) -> RpcResult<CoreUserProfile> {
        assert_eq!(_context.principal(), Some("session-owner"));
        if params.id.get().as_u128() == 1 {
            Ok(profile(params.id))
        } else {
            Err(DeclaredFailure::CoreUserNotFound(params.id).into())
        }
    }

    async fn touch_user(&self, params: TouchUserParams, context: CallContext) -> RpcResult<()> {
        context.emit_user_created(&profile(params.id));
        Ok(())
    }
}

#[tokio::main]
async fn main() {
    let config = ServerConfig {
        daemon_version: "0.1.0".into(),
        ..ServerConfig::default()
    };
    let service = Service(Approvals::default());
    let params = TouchUserParams { id: CoreUserId::new(fixture_types::uuid::Uuid::from_u128(9)) };
    let expires = Instant::now() + Duration::from_secs(60);
    for (caller, target, number) in [
        ("local-owner", "test-checkout", 9),
        ("someone-else", "test-checkout", 10),
        ("local-owner", "another-checkout", 11),
    ] {
        let reviewed = TouchUserParams { id: CoreUserId::new(fixture_types::uuid::Uuid::from_u128(number)) };
        service.0.grant(Approval::core_touch_user(caller, target, &reviewed).unwrap(), expires).unwrap();
    }
    let expired = Approval::core_touch_user("local-owner", "test-checkout", &params).unwrap();
    assert!(service.0.grant(expired, Instant::now()).is_err());
    let excessive = Approval::core_touch_user("local-owner", "test-checkout", &params).unwrap();
    assert!(service.0.grant(excessive, Instant::now() + Duration::from_secs(600)).is_err());
    let state = Arc::new(AtomicU8::new(0));
    let registry = fixture_server::dispatcher::Registry {
        access: Session(state.clone()),
        core_reports: Reports,
        core_users: Users,
        authority: service,
    };
    let gate = state.clone();
    let dispatcher = Dispatcher::new(registry).with_availability(move |method| {
        match (method, gate.load(Ordering::SeqCst)) {
            (Method::CoreGetUserProfile, 4) => Availability::Disabled,
            (Method::CoreGetUserProfile, 5) => Availability::Unavailable,
            _ => Availability::Enabled,
        }
    });
    let local = || CallContext::local(
        fixture_server::runtime::PeerInfo { name: "local".into(), version: "1".into() },
        Default::default(), config.events.clone(),
    );
    let request = || GetUserProfileParams { id: CoreUserId::new(fixture_types::uuid::Uuid::from_u128(1)) };
    for live in [0, 1, 2, 3, 4, 5, 1, 3] {
        state.store(live, Ordering::SeqCst);
        let result = dispatcher.call_core_get_user_profile(request(), local().with_principal(Some("forged".into()))).await;
        match live {
            0 | 1 => assert_eq!(result.unwrap_err().code, fixture_server::runtime::error::UNAUTHORIZED),
            4 => assert_eq!(result.unwrap_err().message, "method disabled"),
            5 => assert_eq!(result.unwrap_err().message, "method temporarily unavailable"),
            _ => assert_eq!(result.unwrap(), profile(request().id)),
        }
    }
    let cancelled = local();
    cancelled.cancel.cancel();
    assert_eq!(dispatcher.call_core_get_user_profile(request(), cancelled).await.unwrap_err().code, fixture_server::runtime::error::CANCELLED);
    assert!(dispatcher.call_core_touch_user(TouchUserParams { id: request().id }, local()).await.is_err());
    serve_stdio(Arc::new(dispatcher), &config).await;
}
