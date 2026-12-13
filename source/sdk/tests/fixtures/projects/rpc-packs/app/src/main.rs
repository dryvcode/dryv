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

struct Service;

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
    serve_stdio(Arc::new(Dispatcher::new(Service)), &config).await;
}
