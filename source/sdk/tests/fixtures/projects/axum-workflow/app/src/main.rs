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
    Caller {
        subject: name.into(),
    }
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
        if run == "fail" {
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
    if std::env::args().nth(1).as_deref() == Some("worker") {
        worker().await;
    }
    fs::create_dir("control_runs").unwrap();
    let exit = Command::new(std::env::current_exe().unwrap())
        .arg("worker")
        .status()
        .unwrap();
    assert_eq!(exit.code(), Some(91));

    let mut app = App::default();
    let alice = caller("alice");
    let bob = caller("bob");
    let trusted = caller("reviewer");
    let approved = event();
    assert_eq!(
        Run::resume(&app, &alice, "uncertain").await.unwrap(),
        State::Parked
    );
    assert_eq!(calls("uncertain"), ["Reserve", "Stage"]);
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
