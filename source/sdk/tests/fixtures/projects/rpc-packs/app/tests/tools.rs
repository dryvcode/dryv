//! The generated command line and MCP tools drive the generated server.

use fixture_client::runtime::{ClientConfig, RpcClient};
use serde_json::{json, Value};

const USER: &str = "00000000-0000-0000-0000-000000000001";

async fn daemon() -> RpcClient {
    let rpc = RpcClient::spawn(env!("CARGO_BIN_EXE_fixture-daemon"), &[], ClientConfig::default())
        .expect("the daemon starts");
    rpc.initialize().await.expect("initialized");
    rpc
}

#[tokio::test]
async fn a_generated_command_reaches_the_daemon() {
    let command = fixture_cli::command("fixture");
    command.clone().debug_assert();
    let group = fixture_cli::OPERATIONS
        .iter()
        .find(|operation| operation.method == "users.get")
        .expect("generated");
    let matches = command
        .try_get_matches_from(["fixture", group.group, group.name, "--id", USER])
        .expect("parses");
    let rpc = daemon().await;
    let result = fixture_cli::run(&rpc, &matches).await.expect("answered");
    assert_eq!(result["id"], USER);
    assert!(fixture_cli::command("fixture")
        .try_get_matches_from(["fixture", group.group, group.name])
        .is_err());
    rpc.close().await;
}

#[tokio::test]
async fn an_agent_lists_and_calls_only_the_exposed_tools() {
    let rpc = daemon().await;
    let requests = [
        json!({ "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {} }),
        json!({ "jsonrpc": "2.0", "method": "notifications/initialized" }),
        json!({ "jsonrpc": "2.0", "id": 2, "method": "tools/list" }),
    ];
    let listed = exchange(&rpc, &requests).await;
    let tools = listed[1]["result"]["tools"].as_array().expect("tools");
    assert_eq!(tools.len(), 2);
    let profile = tools.iter().find(|item| item["name"] == "core_get_user_profile").unwrap();
    assert_eq!(profile["inputSchema"]["required"], json!(["id"]));
    assert_eq!(profile["inputSchema"]["properties"]["id"]["type"], "string");

    let call = json!({ "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": { "name": profile["name"], "arguments": { "id": USER } } });
    let called = exchange(&rpc, &[call]).await;
    assert_eq!(called[0]["result"]["isError"], false);
    let text = called[0]["result"]["content"][0]["text"].as_str().expect("text");
    assert!(text.contains(USER));
    assert_eq!(profile["outputSchema"]["properties"]["id"]["type"], "string");
    assert_eq!(called[0]["result"]["structuredContent"]["id"], USER);

    let hidden = json!({ "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": { "name": "core_touch_user", "arguments": {} } });
    assert_eq!(exchange(&rpc, &[hidden]).await[0]["error"]["code"], -32602);
    rpc.close().await;
}

async fn exchange(rpc: &RpcClient, requests: &[Value]) -> Vec<Value> {
    let input: String = requests.iter().map(|request| format!("{request}\n")).collect();
    let mut output = Vec::new();
    fixture_mcp::serve(rpc, input.as_bytes(), &mut output)
        .await
        .expect("served");
    String::from_utf8(output)
        .expect("utf-8")
        .lines()
        .map(|line| serde_json::from_str(line).expect("json"))
        .collect()
}

/// An application adds its own commands to a generated group and handles them before `run`.
#[test]
fn local_commands_sit_beside_generated_ones() {
    let group = fixture_cli::OPERATIONS
        .iter()
        .find(|operation| operation.method == "users.get")
        .expect("generated");
    let mut command = fixture_cli::command("fixture").mut_subcommand(group.group, |commands| {
        commands.subcommand(clap::Command::new("start").about("Start the daemon"))
    });
    command.clone().debug_assert();
    let help = command
        .find_subcommand_mut(group.group)
        .expect("group")
        .render_help()
        .to_string();
    assert!(help.contains("start") && help.contains(group.name));

    let local = command
        .clone()
        .try_get_matches_from(["fixture", group.group, "start"])
        .expect("parses");
    let (_, chosen) = local.subcommand().expect("group");
    assert_eq!(chosen.subcommand_name(), Some("start"));

    let generated = command
        .try_get_matches_from(["fixture", group.group, group.name, "--id", USER])
        .expect("parses");
    assert_eq!(fixture_cli::request(&generated).expect("request").0, "users.get");
}
