//! Handwritten daemon over stdio. It builds values from the shared types crate only.

use std::sync::Arc;

use fixture_server::runtime::server::{serve_stdio, ServerConfig};
use fixture_server::runtime::{CallContext, RpcResult};
use fixture_server::services::core_service::{CoreService, GetUserProfileParams, TouchUserParams};
use fixture_server::{DeclaredFailure, Dispatcher, EmitEvents};
use fixture_types::models::{
    CoreCreatedAt, CoreDisplayName, CoreUserId, CoreUserProfile, CoreUserStatus,
};
use fixture_types::time::OffsetDateTime;

use fixture_server::dispatcher::{Approval, ApprovalAuthority, Approvals};
use std::time::{Duration, Instant};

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

impl CoreService for Service {
    async fn echo_audit(
        &self,
        params: fixture_server::services::core_service::EchoAuditParams,
        _context: CallContext,
    ) -> RpcResult<fixture_types::models::CoreAudit> {
        Ok(params.audit)
    }

    async fn get_user_profile(&self, params: GetUserProfileParams, _context: CallContext) -> RpcResult<CoreUserProfile> {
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
    serve_stdio(Arc::new(Dispatcher::new(service)), &config).await;
}
