mod delegate;
use fixture_server::runtime::server::{serve_stdio, ServerConfig};
use std::sync::Arc;

#[tokio::main]
async fn main() {
    let storage = fixture_storage::Database::open(std::env::var("FIXTURE_DB").unwrap())
        .await
        .unwrap();
    let server = fixture_server::Dispatcher::new(delegate::Browse(storage));
    serve_stdio(Arc::new(server), &ServerConfig::default()).await;
}
