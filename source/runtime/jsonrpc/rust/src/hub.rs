//! The daemon's Event log: numbers each Event, keeps the recent ones and fans them out.

use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::Serialize;
use serde_json::{json, Value};
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

use crate::framing;
use crate::protocol::{self, SubscribeParams, SubscribeResult, METHOD_EVENT};

/// Events kept for clients that resume. Smaller than a session's queue, so a replay always fits.
const RETAINED: usize = 512;

/// Trusted per-connection authorization. Runs under the log lock, so use a
/// nonblocking lookup and never call back into the hub.
pub type EventAccess = Arc<dyn Fn(&str, Option<&str>) -> bool + Send + Sync>;

#[derive(Clone)]
pub(crate) struct Session {
    pub(crate) id: u64,
    pub(crate) access: Option<EventAccess>,
    pub(crate) tx: mpsc::Sender<String>,
    /// Cancelled when the client reads too slowly to keep up.
    pub(crate) closing: CancellationToken,
}

impl Session {
    fn allows(&self, event: &str, scope: Option<&str>) -> bool {
        self.access.as_ref().is_none_or(|check| check(event, scope))
    }

    /// Queues a line, closing the session when its queue is full. It can resume after reconnecting.
    pub(crate) fn push(&self, line: String) -> bool {
        let queued = self.tx.try_send(line).is_ok();
        if !queued {
            self.closing.cancel();
        }
        queued
    }
}

struct Watcher {
    session: Session,
    events: Option<Vec<String>>,
    scopes: Option<Vec<String>>,
}

impl Watcher {
    /// An Event without a scope concerns every subscriber of its name.
    fn wants(&self, event: &str, scope: Option<&str>) -> bool {
        let listed = |list: &Option<Vec<String>>, value: &str| {
            list.as_ref()
                .is_none_or(|items| items.iter().any(|item| item == value))
        };
        listed(&self.events, event)
            && scope.is_none_or(|scope| listed(&self.scopes, scope))
            && self.session.allows(event, scope)
    }
}

struct Retained {
    seq: u64,
    event: String,
    scope: Option<String>,
    line: String,
}

#[derive(Default)]
struct Log {
    seq: u64,
    retained: VecDeque<Retained>,
    watchers: HashMap<u64, Watcher>,
}

/// Shared by every session of one daemon.
pub struct EventHub {
    /// Changes when the daemon restarts, so old sequence numbers are not mistaken for new ones.
    epoch: String,
    log: Mutex<Log>,
}

impl Default for EventHub {
    fn default() -> Self {
        let started = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0, |elapsed| elapsed.as_nanos());
        Self {
            epoch: format!("{}-{started}", std::process::id()),
            log: Mutex::default(),
        }
    }
}

impl EventHub {
    fn log(&self) -> MutexGuard<'_, Log> {
        self.log
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    /// Publishes an Event to every watching session. Daemon work that no request started uses this.
    pub fn publish<T: Serialize>(&self, event: &str, payload: &T) {
        self.publish_from(None, event, None, payload);
    }

    /// Like `publish`, for an Event that concerns one scope, such as a checkout. Subscribers that
    /// name other scopes do not receive it.
    pub fn publish_scoped<T: Serialize>(&self, event: &str, scope: &str, payload: &T) {
        self.publish_from(None, event, Some(scope), payload);
    }

    /// `caller` also receives the Event when it has not subscribed.
    pub(crate) fn publish_from<T: Serialize>(
        &self,
        caller: Option<&Session>,
        event: &str,
        scope: Option<&str>,
        payload: &T,
    ) {
        let payload = serde_json::to_value(payload).unwrap_or(Value::Null);
        let mut log = self.log();
        log.seq += 1;
        let seq = log.seq;
        let mut params = json!({ "event": event, "seq": seq, "payload": payload });
        if let Some(scope) = scope {
            params["scope"] = Value::from(scope);
        }
        let line = framing::encode(&protocol::notification(METHOD_EVENT, Some(params)));
        if let Some(caller) = caller {
            if !log.watchers.contains_key(&caller.id) && caller.allows(event, scope) {
                caller.push(line.clone());
            }
        }
        log.watchers.retain(|_, watcher| {
            !watcher.wants(event, scope) || watcher.session.push(line.clone())
        });
        log.retained.push_back(Retained {
            seq,
            event: event.to_owned(),
            scope: scope.map(str::to_owned),
            line,
        });
        if log.retained.len() > RETAINED {
            log.retained.pop_front();
        }
    }

    /// Answers `subscribe`, then replays what was missed and follows. Nothing is lost or repeated
    /// between the replay and the live Events, because publishing waits for the same lock.
    pub(crate) fn subscribe(&self, session: Session, id: &Value, params: SubscribeParams) {
        let mut log = self.log();
        let same_daemon = params
            .epoch
            .as_deref()
            .is_none_or(|epoch| epoch == self.epoch);
        let oldest = log
            .retained
            .front()
            .map_or(log.seq.saturating_add(1), |entry| entry.seq);
        let truncated = params.after.is_some_and(|after| {
            !same_daemon || after > log.seq || after < oldest.saturating_sub(1)
        });
        let after = match params.after {
            Some(after) if same_daemon => after,
            Some(_) => 0,
            None => log.seq,
        };
        let result = SubscribeResult {
            epoch: self.epoch.clone(),
            seq: log.seq,
            truncated,
        };
        session.push(framing::encode(&protocol::response(
            id,
            serde_json::to_value(result).unwrap_or(Value::Null),
        )));
        let watcher = Watcher {
            session,
            events: params.events,
            scopes: params.scopes,
        };
        for entry in &log.retained {
            if entry.seq > after && watcher.wants(&entry.event, entry.scope.as_deref()) {
                watcher.session.push(entry.line.clone());
            }
        }
        log.watchers.insert(watcher.session.id, watcher);
    }

    pub(crate) fn remove(&self, session: u64) {
        self.log().watchers.remove(&session);
    }
}
