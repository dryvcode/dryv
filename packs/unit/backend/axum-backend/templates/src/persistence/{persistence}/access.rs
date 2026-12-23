//! Resolve access before a cache hit, replay or execution, on one database snapshot.
use crate::{
    persistence::{
        cache, database,
        plan::Plan,
        replay::{Claim, Receipt},
        trusted_value, validation, Caller, DatabaseService, PolicyEvaluator, Row, Trusted, Wire,
    },
    policies::{PolicyRequest, PolicyTarget},
    ApiError,
};
use sea_orm::{DatabaseTransaction, IsolationLevel, TransactionTrait};

pub(super) struct Attempt {
    pub transaction: DatabaseTransaction,
    pub trusted: Trusted,
    pub receipt: Option<Receipt>,
    pub cached: Option<serde_json::Value>,
}

impl<P: PolicyEvaluator, X: Send + Sync> DatabaseService<P, X> {
    pub(super) async fn authorize(
        &self,
        plan: &Plan,
        input: &Row,
        caller: Option<&Caller>,
        client_key: Option<&str>,
    ) -> Result<Attempt, ApiError> {
        let target = PolicyTarget::resolve(&plan.operation, input)?;
        let isolation = match plan
            .atomic
            .as_ref()
            .and_then(|atomic| atomic.isolation.as_deref())
        {
            Some("serializable") => IsolationLevel::Serializable,
            _ => IsolationLevel::RepeatableRead,
        };
        for _ in 0..3 {
            let transaction = self
                .database
                .begin_with_config(Some(isolation), None)
                .await
                .map_err(|error| database::error_for(plan, error))?;
            // Acquire before the first membership query so a waiting reader sees invalidations.
            cache::lock(&transaction, plan).await?;
            let request = PolicyRequest {
                caller,
                target: &target,
                transaction: &transaction,
            };
            let trusted = self.evaluate(plan, request).await?;
            check_scope(plan, &trusted)?;
            let receipt = Receipt::resolve(plan, caller, &trusted, input, client_key)?;
            let cached = match &receipt {
                None => None,
                Some(key) => match key.claim(&transaction).await? {
                    Claim::Execute => None,
                    Claim::Replay(answer) => Some(answer),
                    Claim::Restart => {
                        transaction
                            .rollback()
                            .await
                            .map_err(|_| ApiError::internal())?;
                        continue;
                    }
                },
            };
            return Ok(Attempt {
                transaction,
                trusted,
                receipt,
                cached,
            });
        }
        Err(ApiError::internal())
    }

    async fn evaluate(&self, plan: &Plan, request: PolicyRequest<'_>) -> Result<Trusted, ApiError> {
        let mut trusted = Trusted::new();
        for any_of in &plan.policies {
            let mut passed = None;
            let mut refused = ApiError::denied();
            for policy in any_of {
                match crate::policies::evaluate(self.policies.as_ref(), policy, request).await {
                    Ok(context) => {
                        // An alternative owner's policy has a value only when it passed.
                        if plan
                            .scopes()
                            .iter()
                            .any(|binding| binding.any_of && &binding.policy == policy)
                        {
                            trusted.insert(policy.clone(), context.clone());
                        }
                        passed.get_or_insert((policy, context));
                    }
                    Err(error) => refused = error,
                }
            }
            let Some((policy, context)) = passed else {
                return Err(refused);
            };
            // Only a policy required on its own supplies trusted values.
            if any_of.len() == 1 {
                trusted.insert(policy.clone(), context);
            }
        }
        Ok(trusted)
    }
}

/// A hit bypasses the SQL predicate. Refuse an absent, blank or invalid owner before
/// looking it up. A policy that didn't pass cannot supply an alternative owner.
fn check_scope(plan: &Plan, trusted: &Trusted) -> Result<(), ApiError> {
    let mut alternative = false;
    for scope in &plan.scope {
        if scope.any_of && !trusted.contains_key(&scope.policy) {
            continue;
        }
        let value = trusted_value(trusted, &scope.policy, &scope.name)?;
        if matches!(value, Wire::Text(text) if text.trim().is_empty()) {
            return Err(ApiError::denied());
        }
        let record = scope
            .through
            .last()
            .map(|step| &step.target)
            .or_else(|| plan.read.as_ref().map(|read| &read.root))
            .or_else(|| plan.write.as_ref().map(|write| &write.root))
            .ok_or_else(ApiError::denied)?;
        let field = plan.schema(record)?.field(&scope.field)?;
        validation::validate_value(plan, field, value, &scope.field, validation::Origin::Input)
            .map_err(|_| ApiError::denied())?;
        alternative |= scope.any_of;
    }
    if !alternative && plan.scope.iter().any(|binding| binding.any_of) {
        return Err(ApiError::denied());
    }
    for step in plan.all_steps() {
        if let Some(operation) = &step.operation {
            check_scope(operation, trusted)?;
        }
    }
    Ok(())
}
