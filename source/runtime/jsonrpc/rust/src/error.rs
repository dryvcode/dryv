//! The one error shape of the protocol, and the codes Dryv fixes.

use std::fmt;

use serde::{Deserialize, Serialize};
use serde_json::Value;

pub const PARSE_ERROR: i64 = -32700;
pub const INVALID_REQUEST: i64 = -32600;
pub const METHOD_NOT_FOUND: i64 = -32601;
pub const INVALID_PARAMS: i64 = -32602;
pub const INTERNAL_ERROR: i64 = -32603;
/// A declared Failure of the Operation (`data.failure` is its code).
pub const FAILURE: i64 = 1000;
pub const CANCELLED: i64 = 1001;
pub const NOT_AVAILABLE: i64 = 1002;
pub const UNAUTHORIZED: i64 = 1003;
pub const NOT_INITIALIZED: i64 = 1004;
/// The session has too many requests in flight.
pub const BUSY: i64 = 1005;
/// Local only (never on the wire): the connection closed before a response arrived.
pub const CONNECTION_CLOSED: i64 = -32001;
/// Local only: the call timed out.
pub const TIMEOUT: i64 = -32002;
/// The two sides speak different protocol versions.
pub const PROTOCOL_MISMATCH: i64 = -32003;

/// `data` of an error: a declared Failure sets `failure` and, when it has one, `payload`.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct ErrorData {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub failure: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub payload: Option<Value>,
}

/// A JSON-RPC error object; also the error type of every call and handler.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct RpcError {
    pub code: i64,
    pub message: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub data: Option<ErrorData>,
}

pub type RpcResult<T> = Result<T, RpcError>;

impl RpcError {
    pub fn new(code: i64, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
            data: None,
        }
    }

    /// A declared Failure: code 1000, `data.failure` and an optional typed payload.
    pub fn failure(code: &str, message: impl Into<String>, payload: Option<Value>) -> Self {
        Self {
            code: FAILURE,
            message: message.into(),
            data: Some(ErrorData {
                failure: Some(code.to_owned()),
                payload,
            }),
        }
    }

    pub fn cancelled() -> Self {
        Self::new(CANCELLED, "cancelled")
    }

    pub fn not_available() -> Self {
        Self::new(NOT_AVAILABLE, "not available")
    }

    pub fn invalid_params(message: impl Into<String>) -> Self {
        Self::new(INVALID_PARAMS, message)
    }

    pub fn internal(message: impl Into<String>) -> Self {
        Self::new(INTERNAL_ERROR, message)
    }

    /// The declared Failure code, when this is one.
    pub fn failure_code(&self) -> Option<&str> {
        self.data.as_ref().and_then(|data| data.failure.as_deref())
    }

    pub fn is(&self, failure: &str) -> bool {
        self.failure_code() == Some(failure)
    }

    pub fn payload(&self) -> Option<&Value> {
        self.data.as_ref().and_then(|data| data.payload.as_ref())
    }
}

impl fmt::Display for RpcError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(formatter, "rpc error {}: {}", self.code, self.message)
    }
}

impl std::error::Error for RpcError {}
