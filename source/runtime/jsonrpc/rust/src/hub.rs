//! The daemon's Event log: numbers each Event, keeps the recent ones and fans them out.

use std::collections::{HashMap, VecDeque};
use std::sync::{Mutex, MutexGuard};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::Serialize;
use serde_json::{json, Value};
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

use crate::framing;
use crate::protocol::{self, SubscribeParams, SubscribeResult, METHOD_EVENT};

/// Events kept for clients that resume. Smaller than a session's queue, so a replay always fits.
const RETAINED: usize = 512;

#[derive(Clone)]
pub(crate) struct Session {
    pub(crate) id: u64,
    pub(crate) tx: mpsc::Sender<String>,
    /// Cancelled when the client reads too slowly to keep up.
    pub(crate) closing: CancellationToken,
}

impl Session {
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
}

impl Watcher {
    fn wants(&self, event: &str) -> bool {
        self.events
            .as_ref()
            .is_none_or(|names| names.iter().any(|name| name == event))
    }
}

#[derive(Default)]
struct Log {
    seq: u64,
    retained: VecDeque<(u64, String, String)>,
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
        self.publish_from(None, event, payload);
    }

    /// `caller` also receives the Event when it has not subscribed.
    pub(crate) fn publish_from<T: Serialize>(
        &self,
        caller: Option<&Session>,
        event: &str,
        payload: &T,
    ) {
        let payload = serde_json::to_value(payload).unwrap_or(Value::Null);
        let mut log = self.log();
        log.seq += 1;
        let seq = log.seq;
        let line = framing::encode(&protocol::notification(
            METHOD_EVENT,
            Some(json!({ "event": event, "seq": seq, "payload": payload })),
        ));
        if let Some(caller) = caller {
            if !log.watchers.contains_key(&caller.id) {
                caller.push(line.clone());
            }
        }
        log.watchers
            .retain(|_, watcher| !watcher.wants(event) || watcher.session.push(line.clone()));
        log.retained.push_back((seq, event.to_owned(), line));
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
        let oldest = log.retained.front().map_or(log.seq + 1, |entry| entry.0);
        let truncated = params
            .after
            .is_some_and(|after| !same_daemon || after + 1 < oldest);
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
        };
        for (seq, event, line) in &log.retained {
            if *seq > after && watcher.wants(event) {
                watcher.session.push(line.clone());
            }
        }
        log.watchers.insert(watcher.session.id, watcher);
    }

    pub(crate) fn remove(&self, session: u64) {
        self.log().watchers.remove(&session);
    }
}
