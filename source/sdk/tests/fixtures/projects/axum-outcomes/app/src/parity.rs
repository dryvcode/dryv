//! A single shared edit crosses the HTTP and RPC boundaries, including a conflict.
use answer_api::routers::{build_desk_records_router, DeskRecordsService};
use answer_client::desk::records::{archive, rename};
use answer_rpc_client::{runtime::*, Client, DeclaredFailure};
use answer_rpc_server::{services::desk_service::DeskService, Dispatcher};
use answer_types::models::{
    DeskArchiveRequest, DeskArchived, DeskEdit, DeskFlag, DeskText, DeskVersion,
};
use std::sync::{Arc, Mutex};
use tokio::sync::Notify;

#[derive(Clone, Default)]
struct Records {
    edits: Arc<Mutex<Vec<DeskEdit>>>,
    started: Arc<Notify>,
    stopped: Arc<Notify>,
}

impl Records {
    fn apply(&self, input: DeskEdit) -> Result<DeskEdit, ()> {
        let mut edits = self.edits.lock().unwrap();
        if *input.version.get() != edits.len() as i64 {
            return Err(());
        }
        edits.push(input.clone());
        Ok(input)
    }
}

#[async_trait::async_trait]
impl DeskRecordsService for Records {
    async fn archive(
        &self,
        input: DeskArchiveRequest,
    ) -> Result<DeskArchived, answer_api::ApiError> {
        let revision = self.edits.lock().unwrap().len().to_string();
        if input
            .revision
            .as_ref()
            .is_some_and(|value| value.get() != revision)
        {
            return Err(answer_api::failures::DeclaredFailure::DeskStale.into());
        }
        Ok(DeskArchived {
            revision: DeskText::new(revision),
        })
    }

    async fn rename(&self, input: DeskEdit) -> Result<DeskEdit, answer_api::ApiError> {
        self.apply(input)
            .map_err(|_| answer_api::failures::DeclaredFailure::DeskStale.into())
    }
}

impl DeskService for Records {
    async fn rename(&self, input: DeskEdit, context: CallContext) -> RpcResult<DeskEdit> {
        if input.title.get() == "pause" {
            self.started.notify_one();
            context.cancel.cancelled().await;
            self.stopped.notify_one();
            return Err(RpcError::cancelled());
        }
        self.apply(input)
            .map_err(|_| answer_rpc_server::DeclaredFailure::DeskStale.into())
    }
}

async fn connect(records: Records) -> Client {
    let (local, remote) = tokio::io::duplex(8192);
    let (reader, writer) = tokio::io::split(local);
    let rpc = RpcClient::new(
        transport::Duplex {
            reader: Box::new(reader),
            writer: Box::new(writer),
            child: None,
        },
        ClientConfig::default(),
    );
    tokio::spawn(async move {
        let (read, write) = tokio::io::split(remote);
        server::serve(
            Arc::new(Dispatcher::new(records)),
            read,
            write,
            &ServerConfig::default(),
        )
        .await;
    });
    rpc.initialize().await.unwrap();
    Client::new(rpc)
}

#[tokio::test]
async fn shared_edit_round_trip() {
    let records = Records::default();
    let router = build_desk_records_router(Arc::new(records.clone()));
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    let http = answer_client::Client::new(&url);
    let server = tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
    let rpc = connect(records.clone()).await;
    let first = DeskEdit {
        record_id: DeskText::new("a b+c/d?%#夏".into()),
        request_id: DeskText::new("request-1".into()),
        version: DeskVersion::new(0),
        title: DeskText::new("".into()),
        note: None,
        notify_members: DeskFlag::new(false),
    };
    let request = DeskArchiveRequest {
        record_id: first.record_id.clone(),
        revision: None,
    };
    let revision = archive(&http, request.clone()).await.unwrap().revision;
    assert_eq!(revision.get(), "0");
    let conditional = DeskArchiveRequest {
        revision: Some(revision),
        ..request
    };
    assert_eq!(
        archive(&http, conditional.clone())
            .await
            .unwrap()
            .revision
            .get(),
        "0"
    );
    assert_eq!(rename(&http, first.clone()).await.unwrap(), first);
    assert_eq!(
        archive(&http, conditional)
            .await
            .unwrap_err()
            .status
            .unwrap()
            .as_u16(),
        412
    );
    let raw = reqwest::Client::new().post(format!("{url}/records/test/archive"));
    let response = raw
        .try_clone()
        .unwrap()
        .header("If-Match", "\"1\"")
        .send()
        .await
        .unwrap();
    assert_eq!(response.status().as_u16(), 200);
    assert_eq!(response.headers()["ETag"], "\"1\"");
    assert_eq!(
        raw.header("If-Match", "W/\"1\"")
            .send()
            .await
            .unwrap()
            .status()
            .as_u16(),
        400
    );
    let stale = rpc.rename(first.clone()).await.unwrap_err();
    assert_eq!(
        DeclaredFailure::from_rpc_error(&stale),
        Some(DeclaredFailure::DeskStale)
    );
    let next = DeskEdit {
        request_id: DeskText::new("request-2".into()),
        version: DeskVersion::new(1),
        note: Some(DeskText::new("edited".into())),
        notify_members: DeskFlag::new(true),
        ..first.clone()
    };
    let paused = DeskEdit {
        title: DeskText::new("pause".into()),
        ..next.clone()
    };
    let cancel = CancellationToken::new();
    let options = CallOptions {
        cancel: Some(cancel.clone()),
        ..CallOptions::default()
    };
    tokio::time::timeout(std::time::Duration::from_secs(5), async {
        let (result, ()) = tokio::join!(rpc.rename_with(paused, options), async {
            records.started.notified().await;
            cancel.cancel();
            records.stopped.notified().await;
        });
        assert_eq!(result.unwrap_err().code, error::CANCELLED);
    })
    .await
    .unwrap();
    rpc.rpc().close().await;
    let rpc = connect(records.clone()).await;
    assert_eq!(rpc.rename(next.clone()).await.unwrap(), next);
    let error = rename(&http, next.clone()).await.unwrap_err();
    assert_eq!(error.status.unwrap().as_u16(), 409);
    assert!(matches!(
        answer_client::DeskRenameFailures::from_error(&error),
        Some(answer_client::DeskRenameFailures::DeclaredDeskStaleFailure(
            _
        ))
    ));
    assert_eq!(*records.edits.lock().unwrap(), vec![first, next]);
    rpc.rpc().close().await;
    server.abort();
}
