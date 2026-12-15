//! The only information available to a request audit sink.
use crate::{security::Caller, ApiError};
use axum::http::StatusCode;
use serde::Serialize;
use std::{sync::Arc, time::SystemTime};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Outcome {
    Pending,
    Succeeded,
    Denied,
    Failed,
}

#[derive(Clone, Debug, Serialize)]
pub struct Entry {
    pub operation: &'static str,
    /// The time the request reached the router, in Unix seconds.
    pub time: u64,
    pub actor: Option<String>,
    pub outcome: Outcome,
    pub request_id: String,
}

/// Persist the pending entry before dispatch. Replace its outcome by request ID on completion.
/// If a request is interrupted, a pending record needs reconciliation by the application.
#[async_trait::async_trait]
pub trait AuditSink: Send + Sync + 'static {
    async fn reserve(&self, entry: &Entry) -> Result<(), ApiError>;
    async fn complete(&self, entry: &Entry) -> Result<(), ApiError>;
}

pub(crate) struct Ticket {
    entry: Entry,
    sink: Arc<dyn AuditSink>,
}

impl Ticket {
    pub(crate) async fn reserve(
        sink: Arc<dyn AuditSink>,
        operation: &'static str,
        time: SystemTime,
        actor: Option<&Caller>,
    ) -> Result<Self, ApiError> {
        let entry = Entry {
            operation,
            time: time
                .duration_since(SystemTime::UNIX_EPOCH)
                .map_err(|_| ApiError::internal())?
                .as_secs(),
            actor: actor.map(|caller| caller.subject.clone()),
            outcome: Outcome::Pending,
            request_id: uuid::Uuid::new_v4().to_string(),
        };
        sink.reserve(&entry)
            .await
            .map_err(|_| ApiError::internal())?;
        Ok(Self { sink, entry })
    }

    pub(crate) async fn complete(mut self, status: StatusCode) -> Result<(), ApiError> {
        self.entry.outcome = match status {
            StatusCode::UNAUTHORIZED | StatusCode::FORBIDDEN | StatusCode::TOO_MANY_REQUESTS => {
                Outcome::Denied
            }
            code if code.is_success() || code.is_redirection() => Outcome::Succeeded,
            _ => Outcome::Failed,
        };
        self.sink
            .complete(&self.entry)
            .await
            .map_err(|_| ApiError::internal())
    }
}
