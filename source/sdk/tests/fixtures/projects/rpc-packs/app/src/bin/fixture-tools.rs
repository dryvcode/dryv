//! Real stdio host for the generated tool adapter and daemon.
use fixture_client::runtime::{ClientConfig, RpcClient};

#[tokio::main]
async fn main() {
    let daemon = std::env::args().nth(1).expect("daemon path");
    let rpc = RpcClient::spawn(&daemon, &[], ClientConfig::default()).unwrap();
    rpc.initialize().await.unwrap();
    fixture_mcp::serve(&rpc, tokio::io::stdin(), tokio::io::stdout())
        .await
        .unwrap();
    rpc.close().await;
}
