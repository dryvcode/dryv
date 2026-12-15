use jobs_api::{
    jobs::{JobId, Jobs, Schedule, ScheduleGuard, Submitter, TasksReconcileInput, Tick},
    ApiError,
};

// 2026-12-14 00:00 and 02:30 Africa/Nairobi (21:00 and 23:30 UTC on the previous day).
const START: i64 = 1_797_195_600;
const DUE: i64 = 1_797_204_600;
const DAY: i64 = 86_400;

fn tick(now: i64) -> Tick {
    Tick {
        enabled_at: START,
        now,
    }
}

fn input() -> TasksReconcileInput {
    TasksReconcileInput {
        counter: jobs_api::models::TasksCounter {
            org: "other".into(),
        },
    }
}

struct Host(&'static str);

#[async_trait::async_trait]
impl ScheduleGuard for Host {
    async fn system(&self, schedule: &'static Schedule) -> Result<String, ApiError> {
        match schedule.operation {
            "#/operations/tasks.Reconcile" => {
                assert_eq!(schedule.across, &["#/schemas/tasks.Counter"])
            }
            "#/operations/tasks.Monitor" => assert!(schedule.across.is_empty()),
            _ => return Err(ApiError::denied()),
        }
        Ok(self.0.into())
    }

    async fn authorize(
        &self,
        system: &Submitter,
        schedule: &'static Schedule,
        policy: &'static str,
    ) -> Result<bool, ApiError> {
        assert!(system.is_system());
        assert_eq!(system.subject(), self.0);
        assert_eq!(schedule.operation, "#/operations/tasks.Reconcile");
        assert_eq!(schedule.across, &["#/schemas/tasks.Counter"]);
        match policy {
            "#/policies/tasks.Member" => Ok(self.0 != "missing-member"),
            "#/policies/tasks.Auditor" if self.0 == "unavailable" => Err(ApiError::internal()),
            "#/policies/tasks.Auditor" => Ok(false),
            "#/policies/tasks.Service" => Ok(self.0 != "no-either"),
            _ => Err(ApiError::denied()),
        }
    }
}

const SYSTEM: Host = Host("alice");

pub async fn before_crash(jobs: &Jobs) -> JobId {
    assert!(jobs
        .schedule_tasks_reconcile(&SYSTEM, tick(DUE - 1), input())
        .await
        .unwrap()
        .is_none());
    for identity in ["", "missing-member", "unavailable", "no-either"] {
        assert!(jobs
            .schedule_tasks_reconcile(&Host(identity), tick(DUE), input())
            .await
            .is_err());
    }
    let (a, b) = tokio::join!(
        jobs.schedule_tasks_reconcile(&SYSTEM, tick(DUE), input()),
        jobs.schedule_tasks_reconcile(&SYSTEM, tick(DUE), input()),
    );
    let (a, b) = (a.unwrap(), b.unwrap());
    assert_ne!(a.is_some(), b.is_some());
    assert!(jobs
        .schedule_tasks_monitor(&SYSTEM, tick(START + 299), ())
        .await
        .unwrap()
        .is_none());
    assert!(jobs
        .schedule_tasks_monitor(&SYSTEM, tick(START + 300), ())
        .await
        .unwrap()
        .is_some());
    a.or(b).unwrap()
}

pub async fn after_crash(jobs: &Jobs) {
    // The first daily occurrence completed. The first interval occurrence is still queued.
    assert!(jobs
        .schedule_tasks_reconcile(&SYSTEM, tick(DUE + DAY - 1), input())
        .await
        .unwrap()
        .is_none());
    assert!(jobs
        .schedule_tasks_monitor(&SYSTEM, tick(START + 599), ())
        .await
        .unwrap()
        .is_none());

    // A delayed tick admits the latest missed occurrence once. A stale tick cannot go back.
    let delayed = jobs
        .schedule_tasks_reconcile(&SYSTEM, tick(DUE + 3 * DAY + 90), input())
        .await
        .unwrap();
    assert!(delayed.is_some());
    assert!(jobs
        .schedule_tasks_reconcile(&SYSTEM, tick(DUE + 2 * DAY), input())
        .await
        .unwrap()
        .is_none());
    assert_eq!(
        jobs.tasks_reconcile
            .run_next(|_, input| async move {
                assert_eq!(input.counter.org, "other");
                Ok(5)
            })
            .await
            .unwrap(),
        delayed
    );
    assert!(jobs
        .tasks_reconcile
        .run_next(|_, _| async { panic!("repeated daily work") })
        .await
        .unwrap()
        .is_none());

    // Elapsed intervals stay aligned to the configured start, independent of polling latency.
    for (elapsed, admitted) in [(988, true), (1199, false), (1200, true), (1200, false)] {
        assert_eq!(
            jobs.schedule_tasks_monitor(&SYSTEM, tick(START + elapsed), ())
                .await
                .unwrap()
                .is_some(),
            admitted
        );
    }
    for _ in 0..3 {
        assert!(jobs
            .tasks_monitor
            .run_next(|work, ()| async move {
                assert!(work.submitter().is_system());
                Ok(())
            })
            .await
            .unwrap()
            .is_some());
    }
    assert!(jobs
        .tasks_monitor
        .run_next(|_, ()| async { panic!("repeated interval work") })
        .await
        .unwrap()
        .is_none());
}
