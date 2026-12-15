mod schedule;
mod submit;

use jobs_api::{
    jobs::{JobId, Jobs, State, Submitter},
    models::TasksDocument,
    security::Caller,
    ApiError,
};
use std::{
    fs,
    process::{self, Command},
    sync::Arc,
};

const DIRECTORY: &str = "state";
const RECEIPTS: &str = "receipts.json";

#[derive(serde::Serialize, serde::Deserialize)]
struct Receipts {
    done: JobId,
    failed: JobId,
    stopped: JobId,
    cancelled: JobId,
    abandoned: JobId,
    pending: JobId,
    scheduled: JobId,
}

fn account(name: &str) -> Submitter {
    Submitter::account(&Caller {
        subject: name.into(),
    })
    .unwrap()
}

async fn before_crash() {
    let jobs = Arc::new(Jobs::open(DIRECTORY).unwrap());
    assert!(Jobs::open(DIRECTORY).is_err());
    let router = submit::router(jobs.clone());
    let queue = &jobs.tasks_export_files;
    let alice = account("alice");
    let bob = account("bob");
    submit::request(&router, "unknown", 403).await;
    submit::request(&router, "bob", 403).await;
    let done = submit::request(&router, "alice", 202).await.unwrap().job;
    assert!(queue.inspect(&bob, &done).await.is_err());
    assert!(queue.cancel(&bob, &done).await.is_err());
    assert!(queue.result(&bob, &done).await.is_err());
    assert_eq!(
        queue.inspect(&alice, &done).await.unwrap().state,
        State::Queued
    );
    let id = queue
        .run_next(|work, input| async move {
            assert_eq!(input.secret, "never expose");
            assert_eq!(work.submitter().subject(), "alice");
            work.progress(1, Some(2)).await?;
            assert!(work.progress(0, None).await.is_err());
            assert!(work.progress(3, None).await.is_err());
            let status = queue.inspect(&account("alice"), work.id()).await?;
            assert_eq!(status.progress.completed, 1);
            assert_eq!(status.progress.total, Some(2));
            assert!(!serde_json::to_string(&status)
                .unwrap()
                .contains("never expose"));
            work.progress(2, None).await?;
            Ok(vec![TasksDocument {
                title: "private result".into(),
            }])
        })
        .await
        .unwrap()
        .unwrap();
    assert_eq!(id, done);
    let failed = submit::request(&router, "alice", 202).await.unwrap().job;
    queue
        .run_next(|_, _| async { Err(ApiError::bad_request("secret worker error")) })
        .await
        .unwrap();
    let stopped = submit::request(&router, "alice", 202).await.unwrap().job;
    queue
        .run_next(|work, _| async move {
            let state = queue.cancel(&account("alice"), work.id()).await?;
            assert!(state.cancellation_requested);
            assert!(work.cancelled().await?);
            assert!(work.progress(1, None).await.is_err());
            Err(ApiError::denied())
        })
        .await
        .unwrap();
    let cancelled = submit::request(&router, "alice", 202).await.unwrap().job;
    queue.cancel(&alice, &cancelled).await.unwrap();
    let abandoned = submit::request(&router, "alice", 202).await.unwrap().job;
    let pending = submit::request(&router, "alice", 202).await.unwrap().job;
    let scheduled = schedule::before_crash(&jobs).await;
    let receipts = Receipts {
        done,
        failed,
        stopped,
        cancelled,
        abandoned,
        pending,
        scheduled,
    };
    fs::write(RECEIPTS, serde_json::to_vec(&receipts).unwrap()).unwrap();
    queue
        .run_next(|work, _| async move {
            assert_eq!(work.id(), &receipts.abandoned);
            work.progress(7, None).await?;
            process::exit(91);
        })
        .await
        .unwrap();
    unreachable!()
}

async fn after_crash() {
    let receipts: Receipts = serde_json::from_slice(&fs::read(RECEIPTS).unwrap()).unwrap();
    let jobs = Jobs::open(DIRECTORY).unwrap();
    let queue = &jobs.tasks_export_files;
    let alice = account("alice");
    let bob = account("bob");
    for (id, state) in [
        (&receipts.done, State::Succeeded),
        (&receipts.failed, State::Failed),
        (&receipts.cancelled, State::Cancelled),
        (&receipts.stopped, State::Cancelled),
        (&receipts.abandoned, State::Interrupted),
        (&receipts.pending, State::Queued),
    ] {
        assert!(queue.inspect(&bob, id).await.is_err());
        assert!(queue.result(&bob, id).await.is_err());
        assert!(queue.cancel(&bob, id).await.is_err());
        let status = queue.inspect(&alice, id).await.unwrap();
        assert_eq!(status.state, state);
        if state != State::Queued {
            assert_eq!(queue.cancel(&alice, id).await.unwrap().state, state);
        }
        assert!(!serde_json::to_string(&status).unwrap().contains("secret"));
    }
    assert_eq!(
        queue
            .inspect(&alice, &receipts.abandoned)
            .await
            .unwrap()
            .progress
            .completed,
        7
    );
    assert_eq!(
        queue.result(&alice, &receipts.done).await.unwrap().unwrap()[0].title,
        "private result"
    );
    let resumed = queue
        .run_next(|work, input| async move {
            assert_eq!(input.secret, "never expose");
            assert_eq!(work.submitter().subject(), "alice");
            Ok(vec![])
        })
        .await
        .unwrap()
        .unwrap();
    assert_eq!(resumed, receipts.pending);
    assert!(queue
        .run_next(|_, _| async { panic!("replayed a terminal run") })
        .await
        .unwrap()
        .is_none());
    let system = Submitter::system("alice").unwrap();
    assert!(jobs
        .tasks_reconcile
        .inspect(&alice, &receipts.scheduled)
        .await
        .is_err());
    assert!(jobs
        .tasks_reconcile
        .cancel(&alice, &receipts.scheduled)
        .await
        .is_err());
    jobs.tasks_reconcile
        .run_next(|work, input| async move {
            assert!(work.submitter().is_system());
            assert_eq!(input.counter.org, "other");
            Ok(42)
        })
        .await
        .unwrap();
    assert_eq!(
        jobs.tasks_reconcile
            .result(&system, &receipts.scheduled)
            .await
            .unwrap(),
        Some(42)
    );
    schedule::after_crash(&jobs).await;
    assert!(jobs
        .tasks_reconcile
        .result(&alice, &receipts.scheduled)
        .await
        .is_err());
}

#[tokio::main]
async fn main() {
    if std::env::args().nth(1).as_deref() == Some("worker") {
        before_crash().await;
    }
    let exit = Command::new(std::env::current_exe().unwrap())
        .arg("worker")
        .status()
        .unwrap();
    assert_eq!(exit.code(), Some(91));
    after_crash().await;
    let state_file = std::path::Path::new(DIRECTORY).join("tasks_export_files.json");
    fs::write(&state_file, b"invalid").unwrap();
    assert!(Jobs::open(DIRECTORY).is_err());
    assert_eq!(fs::read(&state_file).unwrap(), b"invalid");
    println!(
        "Job admission, account isolation, progress, cancellation, scheduled ticks and process restart passed."
    );
}
