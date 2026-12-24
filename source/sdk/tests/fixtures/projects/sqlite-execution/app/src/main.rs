use fixture_server::{
    dispatcher::{Caller, CallerAuthority, Grant, Registry},
    services::notes_service::VisibleScope,
    runtime::server::{serve_stdio, ServerConfig},
    Dispatcher,
};
use fixture_storage::Database;
use std::sync::Arc;

struct Authority;
impl CallerAuthority for Authority {
    fn resolve(&self) -> fixture_server::runtime::RpcResult<Caller> {
        Ok(Caller {
            subject: Some("active".into()),
            grants: vec![Grant::Reader],
            notes_visible: Some(VisibleScope { version: fixture_types::models::NotesVersion::new(2) }),
        })
    }
}

#[tokio::main]
async fn main() {
    let db = Database::open(std::env::var("FIXTURE_DB").unwrap())
        .await
        .unwrap();
    let dispatcher = Dispatcher::new(Registry { notes_library: db, access: Authority });
    serve_stdio(Arc::new(dispatcher), &ServerConfig::default()).await;
}
