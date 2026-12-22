//! One trusted host tick checks the latest due occurrence. No public trigger.
use super::{JobId, Queue, Submitter};
use crate::ApiError;
use jiff::{tz::TimeZone, Timestamp};

/// Unix seconds from trusted deployment configuration and the host clock.
#[derive(Clone, Copy)]
pub struct Tick {
    pub enabled_at: i64,
    pub now: i64,
}

pub(super) enum Cadence {
    Daily {
        hour: i8,
        minute: i8,
        zone: &'static str,
    },
    Interval(i64),
}

pub struct Schedule {
    pub operation: &'static str,
    /// Only these declared schemas allow crossing owners for this operation.
    pub across: &'static [&'static str],
    pub(super) policies: &'static [&'static [&'static str]],
    pub(super) cadence: Cadence,
}

/// Resolve the system identity from trusted deployment state, never from user input.
#[async_trait::async_trait]
pub trait ScheduleGuard: Send + Sync {
    async fn system(&self, schedule: &'static Schedule) -> Result<String, ApiError>;
    /// A refusal may try an alternative in an either group. An error aborts the tick.
    async fn authorize(
        &self,
        system: &Submitter,
        schedule: &'static Schedule,
        policy: &'static str,
    ) -> Result<bool, ApiError>;
}

impl Schedule {
    fn due(&self, tick: Tick) -> Result<Option<i64>, ApiError> {
        let Tick { enabled_at, now } = tick;
        if now < enabled_at {
            return Ok(None);
        }
        let due = match self.cadence {
            Cadence::Interval(every) => {
                let elapsed = now.checked_sub(enabled_at).ok_or_else(ApiError::internal)?;
                if every <= 0 {
                    return Err(ApiError::internal());
                }
                if elapsed < every {
                    return Ok(None);
                }
                now - elapsed % every
            }
            Cadence::Daily { hour, minute, zone } => {
                let fail = |_: jiff::Error| ApiError::internal();
                let zone = TimeZone::get(zone).map_err(fail)?;
                let today = Timestamp::from_second(now)
                    .map_err(fail)?
                    .to_zoned(zone.clone())
                    .date();
                let occurrence = |date: jiff::civil::Date| {
                    zone.to_zoned(date.at(hour, minute, 0, 0))
                        .map(|time| time.timestamp().as_second())
                        .map_err(fail)
                };
                let due = occurrence(today)?;
                if due <= now {
                    due
                } else {
                    occurrence(today.yesterday().map_err(fail)?)?
                }
            }
        };
        Ok((due >= enabled_at && due <= now).then_some(due))
    }

    pub(super) async fn tick<I, O>(
        &'static self,
        queue: &Queue<I, O>,
        guard: &dyn ScheduleGuard,
        tick: Tick,
        input: I,
    ) -> Result<Option<JobId>, ApiError>
    where
        I: serde::Serialize + serde::de::DeserializeOwned + Clone + Send + 'static,
        O: serde::Serialize + serde::de::DeserializeOwned + Clone + Send + 'static,
    {
        let Some(due) = self.due(tick)? else {
            return Ok(None);
        };
        let system = Submitter::system(&guard.system(self).await?)?;
        if !self.across.is_empty() && self.policies.is_empty() {
            return Err(ApiError::denied());
        }
        for alternatives in self.policies {
            let mut allowed = false;
            for policy in *alternatives {
                if guard.authorize(&system, self, policy).await? {
                    allowed = true;
                    break;
                }
            }
            if !allowed {
                return Err(ApiError::denied());
            }
        }
        queue.submit_scheduled(system, due, input).await
    }
}
