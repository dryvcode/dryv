mod host;
use host::{calls, App};
use std::{fs, process::Command};
use workflow_api::{
    models::DemoDecision,
    security::Caller,
    workflows::{
        demo_publish::{Definition, Input, Run},
        Delivery, State, Workflow,
    },
};

fn caller(name: &str) -> Caller {
    Caller::new(name)
}
fn input() -> Input {
    Input {
        release: "release-1".into(),
        digest: "sha256-a".into(),
    }
}
fn event() -> DemoDecision {
    DemoDecision {
        approver: "reviewer".into(),
        release: "release-1".into(),
        digest: "sha256-a".into(),
    }
}
fn message<'a>(run: &'a str, data: &'a DemoDecision) -> Delivery<'a, DemoDecision> {
    Delivery {
        id: "delivery",
        run,
        event: Definition::EVENT,
        plan: Definition::PLAN,
        payload: data,
    }
}

async fn worker() {
    let app = App::default();
    let alice = caller("alice");
    for run in [
        "ok",
        "cancel",
        "fail",
        "timeout",
        "missing",
        "undo",
        "undoCrash",
        "undoSaved",
        "retry",
        "uncertain",
    ] {
        assert_eq!(
            Run::start(&app, &alice, run, input()).await.unwrap(),
            State::Ready
        );
        assert!(
            !Run::deliver(&app, &caller("reviewer"), message(run, &event()))
                .await
                .unwrap()
        );
        assert_eq!(
            Run::resume(&app, &alice, run).await.unwrap(),
            State::Waiting
        );
        if matches!(run, "fail" | "retry") {
            assert!(
                Run::deliver(&app, &caller("reviewer"), message(run, &event()))
                    .await
                    .unwrap()
            );
        }
    }
    unreachable!();
}

#[tokio::main]
async fn main() {
    match std::env::args().nth(1).as_deref() {
        Some("worker") => worker().await,
        Some(run @ ("undoCrash" | "undoSaved")) => {
            Run::cancel(&App::default(), &caller("alice"), run)
                .await
                .unwrap();
            panic!("worker failed to stop at the compensation boundary");
        }
        _ => {}
    }
    fs::create_dir("control_runs").unwrap();
    let exit = Command::new(std::env::current_exe().unwrap())
        .arg("worker")
        .status()
        .unwrap();
    assert_eq!(exit.code(), Some(91));

    let mut app = App::default();
    let alice = caller("alice");
    for (run, exit_code, state) in [
        ("undoCrash", 92, State::Parked),
        ("undoSaved", 93, State::Cancelled),
    ] {
        let exit = Command::new(std::env::current_exe().unwrap())
            .arg(run)
            .status()
            .unwrap();
        assert_eq!(exit.code(), Some(exit_code));
        assert_eq!(calls(run), ["Reserve", "Stage", "Unstage"]);
        for _ in 0..2 {
            assert_eq!(Run::resume(&app, &alice, run).await.unwrap(), state);
        }
        let mut expected = vec!["Reserve", "Stage", "Unstage"];
        if state == State::Cancelled {
            expected.push("Release");
        }
        assert_eq!(calls(run), expected);
    }
    println!("Unacknowledged undo parked. A saved undo resumed with only the remaining step.");
    let bob = caller("bob");
    let trusted = caller("reviewer");
    let approved = event();
    assert_eq!(
        Run::resume(&app, &alice, "uncertain").await.unwrap(),
        State::Parked
    );
    assert_eq!(calls("uncertain"), ["Reserve", "Stage"]);
    assert_eq!(
        Run::reconcile(&app, &alice, "uncertain").await.unwrap(),
        State::Parked
    );
    app.receipts = true;
    assert!(Run::reconcile(&app, &bob, "uncertain").await.is_err());
    app.deny = true;
    assert!(Run::reconcile(&app, &alice, "uncertain").await.is_err());
    app.deny = false;
    assert_eq!(
        Run::reconcile(&app, &alice, "uncertain").await.unwrap(),
        State::Ready
    );
    assert!(Run::reconcile(&app, &alice, "uncertain").await.is_err());
    assert_eq!(
        Run::resume(&app, &alice, "uncertain").await.unwrap(),
        State::Waiting
    );
    assert_eq!(calls("uncertain"), ["Reserve", "Stage"]);
    assert_eq!(
        Run::reconcile(&app, &alice, "undoCrash").await.unwrap(),
        State::Compensating
    );
    assert_eq!(
        Run::resume(&app, &alice, "undoCrash").await.unwrap(),
        State::Cancelled
    );
    assert_eq!(
        calls("undoCrash"),
        ["Reserve", "Stage", "Unstage", "Release"]
    );
    assert!(Run::resume(&app, &alice, "retry").await.is_err());
    assert_eq!(
        Run::resume(&app, &alice, "retry").await.unwrap(),
        State::Parked
    );
    assert_eq!(
        Run::reconcile(&app, &alice, "retry").await.unwrap(),
        State::Ready
    );
    assert_eq!(calls("retry"), ["Reserve", "Stage", "Activate"]);
    // Both workers load the same revision before either can claim the retry.
    app.race = Some(tokio::sync::Barrier::new(2));
    let workers = tokio::join!(
        Run::resume(&app, &alice, "retry"),
        Run::resume(&app, &alice, "retry")
    );
    app.race = None;
    assert!(matches!(
        workers,
        (Ok(State::Succeeded), Err(_)) | (Err(_), Ok(State::Succeeded))
    ));
    assert_eq!(
        Run::resume(&app, &alice, "retry").await.unwrap(),
        State::Succeeded
    );
    println!("Two workers loaded one fenced retry. Only one claimed the next revision.");
    assert_eq!(
        calls("retry"),
        ["Reserve", "Stage", "Activate", "Notify", "Finish"]
    );
    println!("Verified interrupted calls, undo receipts, unknown outcomes and fenced retry.");
    assert!(Run::resume(&app, &bob, "ok").await.is_err());
    assert!(Run::cancel(&app, &bob, "ok").await.is_err());
    assert!(Run::start(&app, &bob, "ok", input()).await.is_err());
    assert!(Run::start(
        &app,
        &alice,
        "ok",
        Input {
            digest: "changed".into(),
            ..input()
        }
    )
    .await
    .is_err());
    assert_eq!(
        Run::start(&app, &alice, "ok", input()).await.unwrap(),
        State::Waiting
    );

    assert!(Run::deliver(&app, &bob, message("ok", &approved))
        .await
        .is_err());
    for wrong in [
        message("missingrun", &approved),
        Delivery {
            event: "other",
            ..message("ok", &approved)
        },
        Delivery {
            plan: "stale",
            ..message("ok", &approved)
        },
        message(
            "ok",
            &DemoDecision {
                release: "release-2".into(),
                ..event()
            },
        ),
        message(
            "ok",
            &DemoDecision {
                digest: "sha256-b".into(),
                ..event()
            },
        ),
    ] {
        assert!(!Run::deliver(&app, &trusted, wrong).await.unwrap());
    }
    assert_eq!(
        Run::resume(&app, &alice, "ok").await.unwrap(),
        State::Waiting
    );
    assert!(!Run::deliver(&app, &trusted, message("fail", &approved))
        .await
        .unwrap());
    for run in ["ok", "missing"] {
        assert!(Run::deliver(&app, &trusted, message(run, &approved))
            .await
            .unwrap());
        assert!(!Run::deliver(&app, &trusted, message(run, &approved))
            .await
            .unwrap());
    }
    app.deny = true;
    assert!(Run::resume(&app, &alice, "ok").await.is_err());
    assert_eq!(calls("ok"), ["Reserve", "Stage"]);
    app.deny = false;
    assert_eq!(
        Run::resume(&app, &alice, "ok").await.unwrap(),
        State::Succeeded
    );
    assert_eq!(
        Run::resume(&app, &alice, "ok").await.unwrap(),
        State::Succeeded
    );
    assert_eq!(
        calls("ok"),
        ["Reserve", "Stage", "Activate", "Notify", "Finish"]
    );
    assert!(!Run::deliver(&app, &trusted, message("ok", &approved))
        .await
        .unwrap());

    assert_eq!(
        Run::resume(&app, &alice, "fail").await.unwrap(),
        State::Failed
    );
    assert_eq!(
        calls("fail"),
        ["Reserve", "Stage", "Activate", "Notify", "Rollback", "Unstage", "Release"]
    );
    assert_eq!(
        Run::resume(&app, &alice, "missing").await.unwrap(),
        State::Parked
    );
    assert_eq!(
        calls("missing"),
        ["Reserve", "Stage", "Activate", "Notify", "Finish"]
    );
    assert_eq!(
        Run::cancel(&app, &alice, "undo").await.unwrap(),
        State::Parked
    );
    assert_eq!(calls("undo"), ["Reserve", "Stage", "Unstage"]);
    assert_eq!(
        Run::cancel(&app, &alice, "cancel").await.unwrap(),
        State::Cancelled
    );
    assert_eq!(calls("cancel"), ["Reserve", "Stage", "Unstage", "Release"]);
    assert!(!Run::deliver(&app, &trusted, message("cancel", &approved))
        .await
        .unwrap());
    app.now = 60;
    assert!(!Run::deliver(&app, &trusted, message("timeout", &approved))
        .await
        .unwrap());
    assert_eq!(
        Run::resume(&app, &alice, "timeout").await.unwrap(),
        State::TimedOut
    );
    assert_eq!(calls("timeout"), ["Reserve", "Stage", "Unstage", "Release"]);
    println!("Workflow correlation, restart, reverse compensation and uncertain effects passed.");
}
