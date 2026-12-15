//! A single-process, file-backed queue. Persist the state transition before exposing it.
use std::{
    collections::VecDeque,
    fs::{self, File, OpenOptions},
    future::Future,
    io::{self, Write},
    path::{Path, PathBuf},
    sync::{Arc, Mutex},
};

use serde::{de::DeserializeOwned, Deserialize, Serialize};
use uuid::Uuid;

use crate::{security::Caller, ApiError};

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
enum Owner {
    Account(String),
    System(String),
}

/// Construct only from verified application state. No wire type deserializes into a submitter.
#[derive(Clone, PartialEq, Eq)]
pub struct Submitter(Owner);

impl Submitter {
    pub fn account(caller: &Caller) -> Result<Self, ApiError> {
        if caller.subject.trim().is_empty() {
            return Err(ApiError::denied());
        }
        Ok(Self(Owner::Account(caller.subject.clone())))
    }

    pub fn system(identity: &str) -> Result<Self, ApiError> {
        if identity.trim().is_empty() {
            return Err(ApiError::denied());
        }
        Ok(Self(Owner::System(identity.to_owned())))
    }

    pub fn subject(&self) -> &str {
        match &self.0 {
            Owner::Account(value) | Owner::System(value) => value,
        }
    }

    pub fn is_system(&self) -> bool {
        matches!(self.0, Owner::System(_))
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct JobId(String);

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum State {
    Queued,
    Running,
    Succeeded,
    Failed,
    Cancelled,
    Interrupted,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize)]
pub struct Progress {
    pub completed: u64,
    pub total: Option<u64>,
}

/// No input, result or worker error is included in progress.
#[derive(Clone, Debug, Serialize)]
pub struct Job {
    pub id: JobId,
    pub state: State,
    pub progress: Progress,
    pub cancellation_requested: bool,
}

#[derive(Clone, Serialize, Deserialize)]
enum Run<I, O> {
    Queued(I),
    Running,
    Succeeded(O),
    Failed,
    Cancelled,
    Interrupted,
}

#[derive(Clone, Serialize, Deserialize)]
struct Entry<I, O> {
    id: JobId,
    owner: Owner,
    progress: Progress,
    cancel: bool,
    run: Run<I, O>,
}

impl<I, O> Entry<I, O> {
    fn status(&self) -> Job {
        Job {
            id: self.id.clone(),
            state: match self.run {
                Run::Queued(_) => State::Queued,
                Run::Running => State::Running,
                Run::Succeeded(_) => State::Succeeded,
                Run::Failed => State::Failed,
                Run::Cancelled => State::Cancelled,
                Run::Interrupted => State::Interrupted,
            },
            progress: self.progress,
            cancellation_requested: self.cancel,
        }
    }
}

#[derive(Clone, Serialize, Deserialize)]
struct Snapshot<I, O> {
    operation: String,
    entries: VecDeque<Entry<I, O>>,
    #[serde(default)]
    last_due: Option<i64>,
}

impl<I, O> Snapshot<I, O> {
    fn enqueue(&mut self, submitter: Submitter, input: I) -> JobId {
        let id = JobId(Uuid::new_v4().to_string());
        self.entries.push_back(Entry {
            id: id.clone(),
            owner: submitter.0,
            progress: Progress::default(),
            cancel: false,
            run: Run::Queued(input),
        });
        id
    }

    fn for_owner(
        &mut self,
        id: &JobId,
        submitter: &Submitter,
    ) -> Result<&mut Entry<I, O>, ApiError> {
        self.entries
            .iter_mut()
            .find(|job| &job.id == id && job.owner == submitter.0)
            .ok_or_else(ApiError::denied)
    }
}

struct Store<I, O> {
    _lock: File,
    path: PathBuf,
    // An uncertain write invalidates this instance. Reopen the last durable state before use.
    data: Option<Snapshot<I, O>>,
}

fn private_file() -> OpenOptions {
    let mut options = OpenOptions::new();
    options.read(true).write(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    options
}

impl<I: Serialize + DeserializeOwned, O: Serialize + DeserializeOwned> Store<I, O> {
    fn commit(&mut self, snapshot: Snapshot<I, O>) -> Result<(), ApiError> {
        let bytes = serde_json::to_vec(&snapshot).map_err(|_| ApiError::internal())?;
        // Refuse a snapshot that cannot restore the typed input or terminal result.
        serde_json::from_slice::<Snapshot<I, O>>(&bytes).map_err(|_| ApiError::internal())?;
        let temp = self.path.with_extension(format!("{}.tmp", Uuid::new_v4()));
        let write = || -> io::Result<()> {
            let mut file = private_file().create_new(true).open(&temp)?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            drop(file);
            fs::rename(&temp, &self.path)?;
            #[cfg(unix)]
            File::open(self.path.parent().ok_or(io::ErrorKind::InvalidInput)?)?.sync_all()?;
            Ok(())
        };
        if write().is_err() {
            let _ = fs::remove_file(temp);
            self.data = None;
            return Err(ApiError::internal());
        }
        self.data = Some(snapshot);
        Ok(())
    }
}

#[derive(Clone)]
pub struct Queue<I, O>(Arc<Mutex<Store<I, O>>>);

pub struct Work<I, O> {
    queue: Queue<I, O>,
    submitter: Submitter,
    id: JobId,
}

impl<I, O> Queue<I, O>
where
    I: Serialize + DeserializeOwned + Clone + Send + 'static,
    O: Serialize + DeserializeOwned + Clone + Send + 'static,
{
    pub(super) fn open(directory: &Path, key: &str, operation: &str) -> Result<Self, ApiError> {
        let fail = |_: io::Error| ApiError::internal();
        fs::create_dir_all(directory).map_err(fail)?;
        let lock = private_file()
            .create(true)
            .truncate(false)
            .open(directory.join(format!("{key}.lock")))
            .map_err(fail)?;
        lock.try_lock().map_err(|_| ApiError::internal())?;
        let path = directory.join(format!("{key}.json"));
        let mut data: Snapshot<I, O> = match File::open(&path) {
            Ok(file) => serde_json::from_reader(file).map_err(|_| ApiError::internal())?,
            Err(error) if error.kind() == io::ErrorKind::NotFound => Snapshot {
                operation: operation.into(),
                entries: VecDeque::new(),
                last_due: None,
            },
            Err(error) => return Err(fail(error)),
        };
        if data.operation != operation {
            return Err(ApiError::internal());
        }
        for item in &mut data.entries {
            if matches!(item.run, Run::Running) {
                item.run = Run::Interrupted;
            }
        }
        let mut store = Store {
            _lock: lock,
            path,
            data: None,
        };
        store.commit(data)?;
        Ok(Self(Arc::new(Mutex::new(store))))
    }

    async fn change<R: Send + 'static>(
        &self,
        f: impl FnOnce(&mut Snapshot<I, O>) -> Result<R, ApiError> + Send + 'static,
    ) -> Result<R, ApiError> {
        self.change_when(|_| true, f)
            .await?
            .ok_or_else(ApiError::internal)
    }

    async fn change_when<R: Send + 'static>(
        &self,
        predicate: impl FnOnce(&Snapshot<I, O>) -> bool + Send + 'static,
        f: impl FnOnce(&mut Snapshot<I, O>) -> Result<R, ApiError> + Send + 'static,
    ) -> Result<Option<R>, ApiError> {
        let store = self.0.clone();
        tokio::task::spawn_blocking(move || {
            let mut store = store.lock().map_err(|_| ApiError::internal())?;
            let data = store.data.as_ref().ok_or_else(ApiError::internal)?;
            if !predicate(data) {
                return Ok(None);
            }
            let mut data = data.clone();
            let result = f(&mut data)?;
            store.commit(data)?;
            Ok(Some(result))
        })
        .await
        .map_err(|_| ApiError::internal())?
    }

    pub(super) async fn submit(&self, submitter: Submitter, input: I) -> Result<JobId, ApiError> {
        self.change(move |data| Ok(data.enqueue(submitter, input)))
            .await
    }

    pub(super) async fn submit_scheduled(
        &self,
        system: Submitter,
        due: i64,
        input: I,
    ) -> Result<Option<JobId>, ApiError> {
        if !system.is_system() {
            return Err(ApiError::denied());
        }
        // The watermark and queued work share one lock and durable snapshot.
        self.change_when(
            move |data| data.last_due.is_none_or(|last| last < due),
            move |data| {
                data.last_due = Some(due);
                Ok(data.enqueue(system, input))
            },
        )
        .await
    }

    async fn read<R: Send + 'static>(
        &self,
        submitter: &Submitter,
        id: &JobId,
        f: impl FnOnce(&Entry<I, O>) -> R + Send + 'static,
    ) -> Result<R, ApiError> {
        let store = self.0.clone();
        let (id, owner) = (id.clone(), submitter.clone());
        tokio::task::spawn_blocking(move || {
            let mut store = store.lock().map_err(|_| ApiError::internal())?;
            let data = store.data.as_mut().ok_or_else(ApiError::internal)?;
            Ok(f(data.for_owner(&id, &owner)?))
        })
        .await
        .map_err(|_| ApiError::internal())?
    }

    pub async fn inspect(&self, submitter: &Submitter, id: &JobId) -> Result<Job, ApiError> {
        self.read(submitter, id, Entry::status).await
    }

    pub async fn result(&self, submitter: &Submitter, id: &JobId) -> Result<Option<O>, ApiError> {
        self.read(submitter, id, |entry| match &entry.run {
            Run::Succeeded(value) => Some(value.clone()),
            _ => None,
        })
        .await
    }

    pub async fn cancel(&self, submitter: &Submitter, id: &JobId) -> Result<Job, ApiError> {
        let (id, owner) = (id.clone(), submitter.clone());
        self.change(move |data| {
            let job = data.for_owner(&id, &owner)?;
            match job.run {
                Run::Queued(_) => job.run = Run::Cancelled,
                Run::Running => job.cancel = true,
                _ => {}
            }
            Ok(job.status())
        })
        .await
    }

    /// Run only from the trusted worker. Recheck the submitter and current permissions
    /// before performing side effects. An abandoned execution is interrupted on restart.
    pub async fn run_next<F, Fut>(&self, execute: F) -> Result<Option<JobId>, ApiError>
    where
        F: FnOnce(Work<I, O>, I) -> Fut,
        Fut: Future<Output = Result<O, ApiError>>,
    {
        let next = self
            .change_when(
                |data| {
                    data.entries
                        .iter()
                        .any(|job| matches!(job.run, Run::Queued(_)))
                },
                |data| {
                    let job = data
                        .entries
                        .iter_mut()
                        .find(|job| matches!(job.run, Run::Queued(_)))
                        .ok_or_else(ApiError::internal)?;
                    let Run::Queued(input) = std::mem::replace(&mut job.run, Run::Running) else {
                        return Err(ApiError::internal());
                    };
                    Ok((job.id.clone(), Submitter(job.owner.clone()), input))
                },
            )
            .await?;
        let Some((id, submitter, input)) = next else {
            return Ok(None);
        };
        let work = Work {
            queue: self.clone(),
            id: id.clone(),
            submitter: submitter.clone(),
        };
        let outcome = execute(work, input).await;
        self.change(move |data| {
            let job = data.for_owner(&id, &submitter)?;
            if !matches!(job.run, Run::Running) {
                return Err(ApiError::internal());
            }
            job.run = match outcome {
                Ok(value) => Run::Succeeded(value),
                Err(_) if job.cancel => Run::Cancelled,
                Err(_) => Run::Failed,
            };
            Ok(Some(id))
        })
        .await
    }
}

impl<I, O> Work<I, O>
where
    I: Serialize + DeserializeOwned + Clone + Send + 'static,
    O: Serialize + DeserializeOwned + Clone + Send + 'static,
{
    pub fn submitter(&self) -> &Submitter {
        &self.submitter
    }
    pub fn id(&self) -> &JobId {
        &self.id
    }
    pub async fn cancelled(&self) -> Result<bool, ApiError> {
        self.queue
            .read(&self.submitter, &self.id, |job| {
                job.cancel || !matches!(job.run, Run::Running)
            })
            .await
    }
    pub async fn progress(&self, completed: u64, total: Option<u64>) -> Result<(), ApiError> {
        let (id, owner) = (self.id.clone(), self.submitter.clone());
        self.queue
            .change(move |data| {
                let job = data.for_owner(&id, &owner)?;
                if job.cancel || !matches!(job.run, Run::Running) {
                    return Err(ApiError::denied());
                }
                let total = total.or(job.progress.total);
                if completed < job.progress.completed
                    || total.is_some_and(|limit| completed > limit)
                    || (job.progress.total.is_some() && total != job.progress.total)
                {
                    return Err(ApiError::bad_request("invalid job progress"));
                }
                job.progress = Progress { completed, total };
                Ok(())
            })
            .await
    }
}
