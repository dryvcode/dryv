use std::{fs, io::ErrorKind, path::PathBuf};
use workflow_api::{
    security::Caller,
    workflows::{
        demo_publish::{Command, Definition, Input},
        *,
    },
    ApiError,
};

#[derive(Default)]
pub struct App {
    pub now: i64,
    pub deny: bool,
    pub receipts: bool,
    pub race: Option<tokio::sync::Barrier>,
}

fn path(run: &str) -> PathBuf {
    assert!(run.chars().all(|c| c.is_ascii_alphanumeric()));
    PathBuf::from("control_runs").join(run)
}

pub fn calls(run: &str) -> Vec<String> {
    fs::read_to_string(path(run).with_extension("calls"))
        .unwrap_or_default()
        .lines()
        .map(String::from)
        .collect()
}

fn read(run: &str) -> Option<Checkpoint<Input, workflow_api::models::DemoDecision>> {
    match fs::read(path(run)) {
        Ok(bytes) => Some(serde_json::from_slice(&bytes).unwrap()),
        Err(error) if error.kind() == ErrorKind::NotFound => None,
        Err(error) => panic!("{error}"),
    }
}

#[async_trait::async_trait]
impl Host<Definition> for App {
    fn now_seconds(&self) -> Result<i64, ApiError> {
        Ok(self.now)
    }
    async fn allow(&self, _: &Caller, _: &str, _: Access) -> Result<(), ApiError> {
        Ok(())
    }
    async fn verify(
        &self,
        sender: &Caller,
        message: &Delivery<'_, workflow_api::models::DemoDecision>,
    ) -> Result<(), ApiError> {
        (sender.subject == "reviewer" && message.payload.approver == sender.subject)
            .then_some(())
            .ok_or_else(ApiError::denied)
    }
    async fn load(
        &self,
        run: &str,
    ) -> Result<Option<Checkpoint<Input, workflow_api::models::DemoDecision>>, ApiError> {
        let row = read(run);
        if let Some(barrier) = &self.race {
            barrier.wait().await;
        }
        Ok(row)
    }
    async fn save(
        &self,
        run: &str,
        expected: Option<u64>,
        next: &Checkpoint<Input, workflow_api::models::DemoDecision>,
    ) -> Result<(), ApiError> {
        let file = path(run);
        let lock = fs::File::create(file.with_extension("lock")).unwrap();
        lock.lock().unwrap();
        if read(run).as_ref().map(Checkpoint::revision) != expected {
            return Err(ApiError::denied());
        }
        let temp = file.with_extension("new");
        fs::write(&temp, serde_json::to_vec(next).unwrap()).unwrap();
        fs::File::open(&temp).unwrap().sync_all().unwrap();
        fs::rename(temp, file).unwrap();
        #[cfg(unix)]
        fs::File::open("control_runs").unwrap().sync_all().unwrap();
        if run == "undoSaved"
            && std::env::args().nth(1).as_deref() == Some(run)
            && calls(run).last().is_some_and(|name| name == "Unstage")
        {
            std::process::exit(93);
        }
        Ok(())
    }

    async fn authorize(
        &self,
        caller: &Caller,
        _: &Invocation<'_>,
        policy: &'static str,
        _: &Command,
    ) -> Result<bool, ApiError> {
        assert_eq!(caller.subject, "alice");
        assert_eq!(policy, "#/policies/demo.Publisher");
        Ok(!self.deny)
    }

    async fn reconcile(
        &self,
        _: &Caller,
        key: &Invocation<'_>,
        command: &Command,
    ) -> Result<Resolution, ApiError> {
        if !self.receipts {
            return Ok(Resolution::Unknown);
        }
        let (release, digest) = match command {
            Command::Stage(r, d) | Command::UndoStage(r, d) | Command::Notify(r, d) => (r, d),
            _ => return Ok(Resolution::Unknown),
        };
        let receipt = path(key.run).with_extension(format!("receipt-{}", key.attempt));
        let expected = format!(
            "{} {} {} {} {} {} {}",
            key.workflow, key.plan, key.operation, key.step, key.undo, release, digest
        );
        match fs::read_to_string(receipt).as_deref() {
            Ok(value) if value == expected => Ok(Resolution::Applied),
            Ok(value) if value == format!("fenced {expected}") => Ok(Resolution::Fenced),
            _ => Ok(Resolution::Unknown),
        }
    }

    async fn dispatch(
        &self,
        caller: &Caller,
        key: &Invocation<'_>,
        command: Command,
    ) -> Result<Effect, ApiError> {
        assert_eq!(caller.subject, "alice");
        assert!(!self.deny);
        assert_eq!(key.workflow, Definition::ID);
        assert_eq!(key.plan, Definition::PLAN);
        let (name, step, undo, release, digest) = match command {
            Command::Reserve(r, d) => ("Reserve", "reserve", false, r, d),
            Command::UndoReserve(r, d) => ("Release", "reserve", true, r, d),
            Command::Stage(r, d) => ("Stage", "stage", false, r, d),
            Command::UndoStage(r, d) => ("Unstage", "stage", true, r, d),
            Command::Activate(review) => {
                assert_eq!(review.approver, "reviewer");
                ("Activate", "activate", false, review.release, review.digest)
            }
            Command::UndoActivate(r, d) => ("Rollback", "activate", true, r, d),
            Command::Notify(r, d) => ("Notify", "notify", false, r, d),
            Command::Finish(r, d) => ("Finish", "finish", false, r, d),
        };
        assert_eq!(key.operation, format!("#/operations/demo.{name}"));
        assert_eq!((key.step, key.undo), (step, undo));
        assert_eq!(
            (release.as_str(), digest.as_str()),
            ("release-1", "sha256-a")
        );
        let receipt = path(key.run).with_extension(format!("receipt-{}", key.attempt));
        let details = format!(
            "{} {} {} {} {} {} {}",
            key.workflow, key.plan, key.operation, key.step, key.undo, release, digest
        );
        if key.run == "retry"
            && name == "Notify"
            && !path(key.run).with_extension("stopped").exists()
        {
            // This attempt ends here and cannot apply an effect later.
            fs::write(&receipt, format!("fenced {details}")).unwrap();
            fs::write(path(key.run).with_extension("stopped"), []).unwrap();
            return Err(ApiError::internal());
        }
        let mut log = calls(key.run);
        assert!(!log.iter().any(|previous| previous == name));
        log.push(name.into());
        fs::write(path(key.run).with_extension("calls"), log.join("\n")).unwrap();
        if matches!(
            (key.run, name),
            ("undoCrash", "Unstage") | ("uncertain", "Stage")
        ) {
            fs::write(&receipt, details).unwrap();
            fs::File::open(&receipt).unwrap().sync_all().unwrap();
        }
        match (key.run, name) {
            ("undoCrash", "Unstage") => std::process::exit(92),
            ("uncertain", "Stage") => std::process::exit(91),
            ("fail", "Notify") | ("missing", "Finish") | ("undo", "Unstage") => {
                Ok(Effect::Rejected)
            }
            _ => Ok(Effect::Applied),
        }
    }
}
