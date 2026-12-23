//! The application owns the execution store, trusted clock and protected operation dispatch.
use crate::{security::Caller, ApiError};
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, PartialEq, Debug, Serialize, Deserialize)]
pub enum State {
    Ready,
    Waiting,
    Compensating,
    Succeeded,
    Failed,
    Cancelled,
    TimedOut,
    Parked,
}

#[derive(Clone, Copy, Serialize, Deserialize)]
pub(super) enum Pending {
    Call,
    Undo,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Checkpoint<I, E> {
    pub(super) definition: String,
    pub(super) plan: String,
    pub(super) run: String,
    pub(super) owner: String,
    pub(super) input: I,
    pub(super) revision: u64,
    pub(super) state: State,
    pub(super) pending: Option<Pending>,
    pub(super) cursor: Option<String>,
    pub(super) completed: Vec<String>,
    pub(super) deadline: Option<i64>,
    pub(super) consumed: Option<(String, E)>,
    pub(super) cause: Option<State>,
}

impl<I, E> Checkpoint<I, E> {
    pub fn revision(&self) -> u64 {
        self.revision
    }
}

pub struct Action {
    pub(super) operation: &'static str,
    pub(super) policies: &'static [&'static [&'static str]],
}

pub struct Step {
    pub(super) name: &'static str,
    pub(super) next: &'static [&'static str],
    pub(super) call: Option<Action>,
    pub(super) undo: Option<Action>,
}

pub trait Workflow: Send + Sync + 'static {
    type Input: Send + Sync + PartialEq;
    type Event: Clone + Send + Sync;
    type Command: Send + Sync;
    const ID: &'static str;
    const PLAN: &'static str;
    const START: &'static str;
    const STEPS: &'static [Step];
    const EVENT: &'static str;
    const TIMEOUT: i64;
    const UNDO_FAILURE: bool;
    const UNDO_CANCEL: bool;
    fn command(
        step: &str,
        undo: bool,
        input: &Self::Input,
        event: Option<&Self::Event>,
    ) -> Result<Self::Command, ApiError>;
    fn matches(input: &Self::Input, event: &Self::Event) -> bool;
}

#[derive(Clone, Copy)]
pub enum Access {
    Start,
    Resume,
    Cancel,
    Reconcile,
}

/// All fields together identify one invocation, including its direction.
pub struct Invocation<'a> {
    pub workflow: &'static str,
    pub plan: &'static str,
    pub run: &'a str,
    pub step: &'static str,
    pub undo: bool,
    /// Revision of the durable intent. A retry has a different revision.
    pub attempt: u64,
    pub operation: &'static str,
}

pub enum Resolution {
    /// A durable receipt confirms this exact effect.
    Applied,
    /// The attempt never applied and the provider has fenced it against late completion.
    Fenced,
    /// Missing evidence, including a missing receipt, leaves the attempt parked.
    Unknown,
}

pub enum Effect {
    Applied,
    /// The operation failed and the host knows it did not apply any effects.
    Rejected,
}

pub struct Delivery<'a, E> {
    pub run: &'a str,
    pub plan: &'a str,
    pub event: &'a str,
    pub id: &'a str,
    pub payload: &'a E,
}

#[async_trait::async_trait]
pub trait Host<W: Workflow>: Send + Sync {
    fn now_seconds(&self) -> Result<i64, ApiError>;
    async fn allow(&self, caller: &Caller, run: &str, action: Access) -> Result<(), ApiError>;
    /// Authenticate the sender and verify the entire envelope before correlation.
    async fn verify(
        &self,
        sender: &Caller,
        message: &Delivery<'_, W::Event>,
    ) -> Result<(), ApiError>;
    /// Load by (W::ID, run) from the application's execution store.
    async fn load(&self, run: &str) -> Result<Option<Checkpoint<W::Input, W::Event>>, ApiError>;
    /// Persist the exact checkpoint atomically. None requires an absent record.
    /// Return an error on conflict or uncertain durability. Never replace a concurrent writer.
    async fn save(
        &self,
        run: &str,
        expected: Option<u64>,
        next: &Checkpoint<W::Input, W::Event>,
    ) -> Result<(), ApiError>;
    async fn authorize(
        &self,
        caller: &Caller,
        key: &Invocation<'_>,
        policy: &'static str,
        command: &W::Command,
    ) -> Result<bool, ApiError>;
    /// Consult the authoritative provider for this exact invocation and command.
    /// Must be idempotent across concurrent reconcilers. Never reissue the command here.
    async fn reconcile(
        &self,
        _caller: &Caller,
        _key: &Invocation<'_>,
        _command: &W::Command,
    ) -> Result<Resolution, ApiError> {
        Ok(Resolution::Unknown)
    }
    /// Invoke the protected application operation with its normal validation and ownership checks.
    /// Errors and interrupted calls leave the run parked for manual resolution.
    async fn dispatch(
        &self,
        caller: &Caller,
        key: &Invocation<'_>,
        command: W::Command,
    ) -> Result<Effect, ApiError>;
}
