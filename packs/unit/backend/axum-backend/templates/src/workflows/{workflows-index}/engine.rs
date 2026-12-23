//! Sequential, single-wait workflows. Every call and every undo has its own durable boundary.
use super::host::*;
use crate::{security::Caller, ApiError};
use std::marker::PhantomData;

pub struct Runner<W>(PhantomData<W>);

impl<W: Workflow> Runner<W> {
    fn step(name: &str) -> Result<&'static Step, ApiError> {
        W::STEPS
            .iter()
            .find(|s| s.name == name)
            .ok_or_else(ApiError::internal)
    }

    fn validate() -> Result<(), ApiError> {
        let mut next = Some(W::START);
        for _ in W::STEPS {
            let step = Self::step(next.ok_or_else(ApiError::internal)?)?;
            if step.next.len() > 1 {
                return Err(ApiError::denied());
            }
            next = step.next.first().copied();
        }
        if next.is_some() || W::TIMEOUT <= 0 {
            return Err(ApiError::denied());
        }
        Ok(())
    }

    async fn load(
        host: &impl Host<W>,
        run: &str,
    ) -> Result<Option<Checkpoint<W::Input, W::Event>>, ApiError> {
        Self::validate()?;
        if run.trim().is_empty() {
            return Err(ApiError::denied());
        }
        let checkpoint = host.load(run).await?;
        if let Some(row) = &checkpoint {
            if row.definition != W::ID
                || row.plan != W::PLAN
                || row.run != run
                || row.owner.trim().is_empty()
            {
                return Err(ApiError::denied());
            }
        }
        Ok(checkpoint)
    }

    async fn save(
        host: &impl Host<W>,
        row: &mut Checkpoint<W::Input, W::Event>,
    ) -> Result<(), ApiError> {
        let previous = row.revision;
        row.revision = previous.checked_add(1).ok_or_else(ApiError::internal)?;
        host.save(&row.run, Some(previous), row).await
    }

    pub async fn start(
        host: &impl Host<W>,
        caller: &Caller,
        run: &str,
        input: W::Input,
    ) -> Result<State, ApiError> {
        if caller.subject.trim().is_empty() {
            return Err(ApiError::denied());
        }
        host.allow(caller, run, Access::Start).await?;
        if let Some(row) = Self::load(host, run).await? {
            if row.owner != caller.subject || row.input != input {
                return Err(ApiError::denied());
            }
            return Ok(row.state);
        }
        let row = Checkpoint {
            run: run.into(),
            definition: W::ID.into(),
            plan: W::PLAN.into(),
            owner: caller.subject.clone(),
            input,
            revision: 0,
            state: State::Ready,
            pending: None,
            cursor: Some(W::START.into()),
            completed: vec![],
            deadline: None,
            consumed: None,
            cause: None,
        };
        host.save(run, None, &row).await?;
        Ok(State::Ready)
    }

    /// Only a verified message for this run may consume the wait. Dispatch requires a separate resume.
    pub async fn deliver(
        host: &impl Host<W>,
        sender: &Caller,
        message: Delivery<'_, W::Event>,
    ) -> Result<bool, ApiError> {
        if sender.subject.trim().is_empty() {
            return Err(ApiError::denied());
        }
        host.verify(sender, &message).await?;
        if message.event != W::EVENT || message.plan != W::PLAN || message.id.trim().is_empty() {
            return Ok(false);
        }
        let Some(mut row) = Self::load(host, message.run).await? else {
            return Ok(false);
        };
        if row.state != State::Waiting
            || row.consumed.is_some()
            || host.now_seconds()? >= row.deadline.ok_or_else(ApiError::internal)?
            || !W::matches(&row.input, message.payload)
        {
            return Ok(false);
        }
        let step = Self::step(row.cursor.as_deref().ok_or_else(ApiError::internal)?)?;
        if step.call.is_some() {
            return Err(ApiError::internal());
        }
        row.consumed = Some((message.id.into(), message.payload.clone()));
        row.deadline = None;
        row.cursor = step.next.first().map(|next| (*next).to_owned());
        row.state = State::Ready;
        Self::save(host, &mut row).await?;
        Ok(true)
    }

    pub async fn cancel(
        host: &impl Host<W>,
        caller: &Caller,
        run: &str,
    ) -> Result<State, ApiError> {
        Self::advance(host, caller, run, Access::Cancel).await
    }

    pub async fn resume(
        host: &impl Host<W>,
        caller: &Caller,
        run: &str,
    ) -> Result<State, ApiError> {
        Self::advance(host, caller, run, Access::Resume).await
    }

    fn stop(row: &mut Checkpoint<W::Input, W::Event>, reason: State) {
        row.cause = Some(reason);
        row.deadline = None;
        row.state = match reason {
            State::Cancelled if !W::UNDO_CANCEL => State::Cancelled,
            State::Failed | State::TimedOut if !W::UNDO_FAILURE => State::Parked,
            _ => State::Compensating,
        };
    }

    async fn advance(
        host: &impl Host<W>,
        caller: &Caller,
        run: &str,
        access: Access,
    ) -> Result<State, ApiError> {
        host.allow(caller, run, access).await?;
        let mut row = Self::load(host, run).await?.ok_or_else(ApiError::denied)?;
        if row.owner != caller.subject {
            return Err(ApiError::denied());
        }
        if matches!(access, Access::Cancel) && matches!(row.state, State::Ready | State::Waiting) {
            Self::stop(&mut row, State::Cancelled);
            Self::save(host, &mut row).await?;
        }
        loop {
            match row.state {
                State::Ready => {
                    let Some(cursor) = &row.cursor else {
                        row.state = State::Succeeded;
                        Self::save(host, &mut row).await?;
                        return Ok(row.state);
                    };
                    let step = Self::step(cursor)?;
                    if let Some(action) = &step.call {
                        Self::invoke(host, caller, &mut row, step, action, false).await?;
                    } else {
                        if row.consumed.is_some() {
                            return Err(ApiError::denied());
                        }
                        row.deadline = Some(
                            host.now_seconds()?
                                .checked_add(W::TIMEOUT)
                                .ok_or_else(ApiError::internal)?,
                        );
                        row.state = State::Waiting;
                        Self::save(host, &mut row).await?;
                        return Ok(row.state);
                    }
                }
                State::Waiting => {
                    if host.now_seconds()? < row.deadline.ok_or_else(ApiError::internal)? {
                        return Ok(State::Waiting);
                    }
                    Self::stop(&mut row, State::TimedOut);
                    Self::save(host, &mut row).await?;
                }
                State::Compensating => {
                    let Some(last) = row.completed.last() else {
                        row.state = row.cause.ok_or_else(ApiError::internal)?;
                        Self::save(host, &mut row).await?;
                        return Ok(row.state);
                    };
                    let step = Self::step(last)?;
                    let Some(undo) = &step.undo else {
                        row.state = State::Parked;
                        Self::save(host, &mut row).await?;
                        return Ok(row.state);
                    };
                    Self::invoke(host, caller, &mut row, step, undo, true).await?;
                }
                _ => return Ok(row.state),
            }
        }
    }

    /// Resolve an interrupted invocation without dispatching anything. A separate
    /// resume rechecks authority for every remaining step, including a fenced retry.
    pub async fn reconcile(
        host: &impl Host<W>,
        caller: &Caller,
        run: &str,
    ) -> Result<State, ApiError> {
        host.allow(caller, run, Access::Reconcile).await?;
        let mut row = Self::load(host, run).await?.ok_or_else(ApiError::denied)?;
        if row.owner != caller.subject || row.state != State::Parked {
            return Err(ApiError::denied());
        }
        let undo = matches!(row.pending.ok_or_else(ApiError::denied)?, Pending::Undo);
        let name = if undo {
            row.completed.last()
        } else {
            row.cursor.as_ref()
        };
        let step = Self::step(name.ok_or_else(ApiError::internal)?)?;
        let action = if undo { &step.undo } else { &step.call };
        let action = action.as_ref().ok_or_else(ApiError::internal)?;
        let (key, command) =
            Self::prepare(host, caller, &row, step, action, undo, row.revision).await?;
        let outcome = host.reconcile(caller, &key, &command).await?;
        match outcome {
            Resolution::Unknown => return Ok(State::Parked),
            Resolution::Applied => Self::applied(&mut row, step, undo),
            Resolution::Fenced => {
                row.state = if undo {
                    State::Compensating
                } else {
                    State::Ready
                };
            }
        }
        row.pending = None;
        Self::save(host, &mut row).await?;
        Ok(row.state)
    }

    async fn prepare<'a>(
        host: &impl Host<W>,
        caller: &Caller,
        row: &'a Checkpoint<W::Input, W::Event>,
        step: &'static Step,
        action: &Action,
        undo: bool,
        attempt: u64,
    ) -> Result<(Invocation<'a>, W::Command), ApiError> {
        let key = Invocation {
            workflow: W::ID,
            plan: W::PLAN,
            run: &row.run,
            step: step.name,
            undo,
            operation: action.operation,
            attempt,
        };
        let command = W::command(
            step.name,
            undo,
            &row.input,
            row.consumed.as_ref().map(|(_, payload)| payload),
        )?;

        for alternatives in action.policies {
            let mut allowed = false;
            for policy in *alternatives {
                if host.authorize(caller, &key, policy, &command).await? {
                    allowed = true;
                    break;
                }
            }
            if !allowed {
                return Err(ApiError::denied());
            }
        }
        Ok((key, command))
    }

    fn applied(row: &mut Checkpoint<W::Input, W::Event>, step: &Step, undo: bool) {
        if undo {
            row.completed.pop();
            row.state = State::Compensating;
        } else {
            row.completed.push(step.name.into());
            row.cursor = step.next.first().map(|next| (*next).to_owned());
            row.state = if row.cursor.is_some() {
                State::Ready
            } else {
                State::Succeeded
            };
        }
    }

    async fn invoke(
        host: &impl Host<W>,
        caller: &Caller,
        row: &mut Checkpoint<W::Input, W::Event>,
        step: &'static Step,
        action: &Action,
        undo: bool,
    ) -> Result<(), ApiError> {
        let attempt = row.revision.checked_add(1).ok_or_else(ApiError::internal)?;
        let (key, command) = Self::prepare(host, caller, row, step, action, undo, attempt).await?;
        let run = key.run.to_owned();
        let key = Invocation { run: &run, ..key };
        // A crash after dispatch can never authorize a blind retry or a speculative undo.
        row.state = State::Parked;
        row.pending = Some(if undo { Pending::Undo } else { Pending::Call });
        Self::save(host, row).await?;
        match host.dispatch(caller, &key, command).await? {
            Effect::Applied => Self::applied(row, step, undo),
            Effect::Rejected if undo => (),
            Effect::Rejected => Self::stop(row, State::Failed),
        }
        row.pending = None;
        Self::save(host, row).await
    }
}
