use std::fmt;

/// A failure of the storage layer.
#[derive(Debug)]
pub enum Error {
    /// A generated operation could not satisfy its storage contract.
    Contract,
    Cursor,
    InvalidBatch,
    /// A guarded write selected no row.
    Missing,
    /// SQLite rejected the statement, including constraint violations.
    Sqlite(rusqlite::Error),
    /// A value could not be converted to or from its contract type.
    Value(serde_json::Error),
    /// The existing database cannot be upgraded without losing data. Nothing was changed.
    Migration(String),
    /// The blocking task did not finish.
    Task(tokio::task::JoinError),
}

pub type Result<T> = std::result::Result<T, Error>;

impl fmt::Display for Error {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Contract => write!(formatter, "invalid storage contract"),
            Self::InvalidBatch => write!(formatter, "invalid batch"),
            Self::Cursor => write!(formatter, "invalid continuation or page size"),
            Self::Missing => write!(formatter, "record not found"),
            Self::Sqlite(error) => write!(formatter, "sqlite: {error}"),
            Self::Value(error) => write!(formatter, "value: {error}"),
            Self::Migration(reason) => write!(formatter, "migration: {reason}"),
            Self::Task(error) => write!(formatter, "task: {error}"),
        }
    }
}

impl std::error::Error for Error {}

impl From<rusqlite::Error> for Error {
    fn from(error: rusqlite::Error) -> Self {
        Self::Sqlite(error)
    }
}

impl From<serde_json::Error> for Error {
    fn from(error: serde_json::Error) -> Self {
        Self::Value(error)
    }
}

impl From<tokio::task::JoinError> for Error {
    fn from(error: tokio::task::JoinError) -> Self {
        Self::Task(error)
    }
}
