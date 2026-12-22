//! The conformance fixture contract (`users.get`, `users.touch`,
//! `system.ping`) as a hand-written handler, for testing the runtime against `source/runtime/jsonrpc/transcripts`.

use serde_json::{json, Value};

use crate::error::{self, RpcError, RpcResult};
use crate::server::{BoxFuture, CallContext, Handler};

pub const FIXTURE_TOKEN: &str = "fixture-token";

fn profile(id: &Value) -> Value {
    json!({ "id": id, "externalCustomerId": "c1", "displayName": "Ada", "status": "active", "createdAt": "2026-01-01T00:00:00Z" })
}

/// Also serves `slow` (waits until cancelled) and `work` (reports progress), used by the runtime's own tests.
pub struct FixtureHandler;

impl Handler for FixtureHandler {
    fn call(
        &self,
        method: String,
        params: Value,
        context: CallContext,
    ) -> BoxFuture<RpcResult<Value>> {
        Box::pin(async move {
            match method.as_str() {
                "users.get" => match params.get("id").and_then(Value::as_str) {
                    None => Err(RpcError::invalid_params("invalid params")),
                    Some("u1") => Ok(profile(&json!("u1"))),
                    Some(other) => Err(RpcError::failure(
                        "user_not_found",
                        "user not found",
                        Some(json!(other)),
                    )),
                },
                "users.touch" => match params.get("id") {
                    Some(id) if id.is_string() => {
                        context.emit("UserCreated", &profile(id));
                        Ok(Value::Null)
                    }
                    _ => Err(RpcError::invalid_params("invalid params")),
                },
                "system.ping" => Ok(Value::Null),
                "agent.run" => Ok(json!("dispatched")),
                "slow" => {
                    context.cancel.cancelled().await;
                    Err(RpcError::cancelled())
                }
                "work" => {
                    context.progress(crate::Progress {
                        message: Some("copying".into()),
                        done: Some(1),
                        total: Some(2),
                    });
                    Ok(Value::Null)
                }
                other => Err(RpcError::new(
                    error::METHOD_NOT_FOUND,
                    format!("method not found: {other}"),
                )),
            }
        })
    }
}
