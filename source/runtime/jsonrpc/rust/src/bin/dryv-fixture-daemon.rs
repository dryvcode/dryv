//! A daemon for the end-to-end tests of generated clients: serves the fixture contract on stdio, or on a
//! local socket with `--socket <path>`.

use std::sync::Arc;

use dryv_jsonrpc_runtime::server::{serve_socket, serve_stdio, ServerConfig};
use dryv_jsonrpc_runtime::testing::{FixtureHandler, FIXTURE_TOKEN};

#[tokio::main]
async fn main() {
    let config = ServerConfig {
        daemon_version: "0.1.0".into(),
        token: Some(FIXTURE_TOKEN.into()),
        ..ServerConfig::default()
    };
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(String::as_str) {
        Some("--socket") => serve_socket(Arc::new(FixtureHandler), &args[2], Arc::new(config))
            .await
            .expect("socket server"),
        _ => serve_stdio(Arc::new(FixtureHandler), &config).await,
    }
}
