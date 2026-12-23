//! Shared by every process using the same database. A read and its fill use the same
//! transaction. Invalidations commit with writes and disappear on rollback.
use super::{plan::Plan, Row, Trusted, Wire};
use crate::ApiError;
use sea_orm::{ConnectionTrait, DatabaseTransaction, DbBackend, Statement};
use sha2::{Digest, Sha256};

pub const CACHE_TABLE: &str = "CREATE TABLE dryv_read_cache (
    identity_hash bytea PRIMARY KEY,
    operation text NOT NULL,
    answer bytea NOT NULL,
    expires_at timestamptz NOT NULL
)";

const MAX_ENTRIES: i64 = 512;
const MAX_ANSWER_BYTES: usize = 512 * 1024;

/// Lock before the first snapshot, including before replay reservation. Concurrent cache
/// users must see the winner's commit before they read either cached or application rows.
/// Unrelated operations never acquire this lock.
pub(super) async fn lock(tx: &DatabaseTransaction, plan: &Plan) -> Result<(), ApiError> {
    if plan.cache_seconds.is_some() || !plan.invalidates.is_empty() {
        tx.execute_unprepared("LOCK TABLE dryv_read_cache IN SHARE ROW EXCLUSIVE MODE")
            .await
            .map_err(|_| ApiError::internal())?;
    }
    Ok(())
}

pub(super) async fn invalidate(tx: &DatabaseTransaction, plan: &Plan) -> Result<(), ApiError> {
    for operation in &plan.invalidates {
        tx.execute_raw(Statement::from_sql_and_values(
            DbBackend::Postgres,
            "DELETE FROM dryv_read_cache WHERE operation = $1",
            [operation.clone().into()],
        ))
        .await
        .map_err(|_| ApiError::internal())?;
    }
    Ok(())
}

pub(super) struct Key {
    identity: Vec<u8>,
    ttl: i64,
}

impl Key {
    pub(super) fn resolve(
        plan: &Plan,
        authority: &super::cursor::Authority<'_>,
        trusted: &Trusted,
        input: &Row,
    ) -> Result<Option<Self>, ApiError> {
        let Some(ttl) = plan.cache_seconds else {
            return Ok(None);
        };
        if ttl <= 0
            || plan.read.is_none()
            || plan.write.is_some()
            || plan.atomic.is_some()
            || plan.emits()
            || plan.idempotency.is_some()
            || !plan.invalidates.is_empty()
        {
            return Err(ApiError::internal());
        }
        let subject = if plan.cache_shared {
            if plan.authenticated
                || !plan.policies.is_empty()
                || !plan.scope.is_empty()
                || !trusted.is_empty()
            {
                return Err(ApiError::denied());
            }
            None
        } else {
            // There is no safe implicit cache partition for an anonymous visitor.
            let Some(caller) = authority.caller else {
                return Ok(None);
            };
            if caller.subject.trim().is_empty() {
                return Err(ApiError::denied());
            }
            Some(caller.subject.as_str())
        };
        // Trusted contains only verified policy values, including each granted owner.
        // Both maps have stable key order. A changed plan has a distinct cache key.
        let cursor_partition = plan
            .read
            .as_ref()
            .and_then(|read| read.keyset.as_ref())
            .map(|_| {
                (
                    authority.partition(),
                    authority.subject(),
                    authority.revision,
                )
            });
        let data = serde_json::to_vec(&(
            authority.document,
            authority.ranking,
            subject,
            trusted,
            input,
            cursor_partition,
        ))
        .map_err(|_| ApiError::internal())?;
        Ok(Some(Self {
            identity: Sha256::digest(data).to_vec(),
            ttl,
        }))
    }

    pub(super) async fn lookup(&self, tx: &DatabaseTransaction) -> Result<Option<Wire>, ApiError> {
        let Some(hit) = tx.query_one_raw(Statement::from_sql_and_values(
            DbBackend::Postgres,
            "SELECT answer FROM dryv_read_cache WHERE identity_hash = $1 AND expires_at > clock_timestamp()",
            [self.identity.clone().into()],
        )).await.map_err(|_| ApiError::internal())? else {
            return Ok(None);
        };
        let body: Vec<u8> = hit
            .try_get("", "answer")
            .map_err(|_| ApiError::internal())?;
        serde_json::from_slice(&body)
            .map(Some)
            .map_err(|_| ApiError::internal())
    }

    pub(super) async fn fill(
        &self,
        tx: &DatabaseTransaction,
        operation: &str,
        value: &Wire,
    ) -> Result<(), ApiError> {
        let body = serde_json::to_vec(value).map_err(|_| ApiError::internal())?;
        if body.len() > MAX_ANSWER_BYTES {
            return Ok(());
        }
        tx.execute_unprepared("DELETE FROM dryv_read_cache WHERE expires_at <= clock_timestamp()")
            .await
            .map_err(|_| ApiError::internal())?;
        tx.execute_raw(Statement::from_sql_and_values(
            DbBackend::Postgres,
            "INSERT INTO dryv_read_cache (identity_hash, operation, answer, expires_at)
             VALUES ($1, $2, $3, clock_timestamp() + $4::bigint * interval '1 second')",
            [
                self.identity.clone().into(),
                operation.to_owned().into(),
                body.into(),
                self.ttl.into(),
            ],
        ))
        .await
        .map_err(|_| ApiError::internal())?;
        tx.execute_raw(Statement::from_sql_and_values(
            DbBackend::Postgres,
            "DELETE FROM dryv_read_cache WHERE identity_hash IN (
                SELECT identity_hash FROM dryv_read_cache ORDER BY expires_at DESC, identity_hash OFFSET $1
             )",
            [MAX_ENTRIES.into()],
        ))
        .await
        .map_err(|_| ApiError::internal())?;
        Ok(())
    }
}
