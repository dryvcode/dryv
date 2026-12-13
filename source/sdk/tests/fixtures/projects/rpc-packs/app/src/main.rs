//! Handwritten daemon over stdio. It builds values from the shared types crate only.

use std::sync::Arc;

use fixture_server::runtime::server::{serve_stdio, ServerConfig};
use fixture_server::runtime::{CallContext, RpcResult};
use fixture_server::services::core_service::{CoreService, GetUserProfileParams, TouchUserParams};
use fixture_server::{DeclaredFailure, Dispatcher, EmitEvents};
use fixture_types::models::{CoreUserProfile, CoreUserStatus};
use serde_json::json;

struct Service;

fn profile(id: String) -> CoreUserProfile {
    CoreUserProfile {
        id,
        display_name: "Ada".into(),
        nickname: Some(None),
        status: CoreUserStatus::AdminUser,
        created_at: "2026-01-01T00:00:00Z".into(),
    }
}

impl CoreService for Service {
    async fn get_user_profile(&self, params: GetUserProfileParams, _context: CallContext) -> RpcResult<CoreUserProfile> {
        if params.id == "u1" {
            Ok(profile(params.id))
        } else {
            Err(DeclaredFailure::CoreUserNotFound(json!(params.id)).into())
        }
    }

    async fn touch_user(&self, params: TouchUserParams, context: CallContext) -> RpcResult<()> {
        context.emit_user_created(&profile(params.id));
        Ok(())
    }
}

#[tokio::main]
async fn main() {
    let config = ServerConfig { daemon_version: "0.1.0".into(), token: None };
    serve_stdio(Arc::new(Dispatcher::new(Service)), &config).await;
}
