//! Run discovery and typed calls through separate tool and daemon processes.
use serde_json::{json, Value};
use std::{process::Stdio, time::Duration};
use tokio::{io::AsyncWriteExt, process::Command, time::timeout};

#[tokio::test]
async fn discovery_and_nested_calls_cross_stdio() {
    let mut child = Command::new(env!("CARGO_BIN_EXE_fixture-tools"))
        .arg(env!("CARGO_BIN_EXE_fixture-daemon"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .kill_on_drop(true)
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let request = |id: usize, args: Value| {
        json!({"jsonrpc":"2.0","method":"tools/call","id":id,
        "params":{"name":"core_echo_audit","arguments":args}})
    };
    let audit = json!({"entries":["Ada","Ben"],"notes":null,
        "children":[{"entries":["Child"],"detail":{"kind":"enabled","value":false},
            "children":[{"entries":["Leaf"],"detail":{"kind":"label","value":""}}]}]});
    for message in [
        json!({"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}),
        json!({"jsonrpc":"2.0","method":"notifications/initialized"}),
        json!({"jsonrpc":"2.0","id":2,"method":"tools/list"}),
        request(3, json!({"audit":audit})),
        request(4, json!({"audit":{"entries":[]}})),
        request(5, json!({"audit":{"entries":["One","Two","Three"]}})),
        request(6, json!({"audit":{"entries":["Ada"],"extra":1}})),
        request(7, json!({"audit":audit,"extra":true})),
        request(8, json!({"audit":{"entries":["Ada"],"notes":[]}})),
        request(9, json!({"audit":null})),
        json!({"jsonrpc":"2.0","method":"tools/call","id":10,"params":{"name":"core_touch_user","arguments":{}}}),
        json!({"jsonrpc":"2.0","method":"ping","id":11}),
        request(
            12,
            json!({"audit":{"entries":["Root"],"children":[{"entries":[]}]}}),
        ),
        request(
            13,
            json!({"audit":{"entries":["Root"],"detail":{"kind":"bogus","value":false}}}),
        ),
        request(
            14,
            json!({"audit":{"entries":["Root"],"detail":{"kind":"enabled","value":"no"}}}),
        ),
        request(
            15,
            json!({"audit":{"entries":["Root"],"detail":{"kind":"enabled","value":true,"other":1}}}),
        ),
    ] {
        input
            .write_all(format!("{message}\n").as_bytes())
            .await
            .unwrap();
    }
    drop(input);
    let output = timeout(Duration::from_secs(20), child.wait_with_output())
        .await
        .unwrap()
        .unwrap();
    assert!(output.status.success());
    let rows: Vec<Value> = String::from_utf8(output.stdout)
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    assert_eq!(rows.len(), 15);
    for (i, row) in rows.iter().enumerate() {
        assert_eq!(row["id"], i + 1);
    }
    let tools = rows[1]["result"]["tools"].as_array().unwrap();
    assert_eq!(tools.len(), 2);
    let tool = tools
        .iter()
        .find(|item| item["name"] == "core_echo_audit")
        .unwrap();
    let root = &tool["inputSchema"];
    assert_eq!(root["additionalProperties"], false);
    let schema = &root["properties"]["audit"];
    let nested = match schema["$ref"].as_str() {
        Some(path) => root.pointer(path.strip_prefix('#').unwrap()).unwrap(),
        None => schema,
    };
    assert_eq!(nested["properties"]["entries"]["minItems"], 1);
    assert_eq!(nested["properties"]["entries"]["maxItems"], 2);
    assert_eq!(nested["additionalProperties"], false);
    assert_eq!(tool["outputSchema"]["properties"]["entries"]["maxItems"], 2);
    for (document, shape) in [
        (root, nested),
        (&tool["outputSchema"], &tool["outputSchema"]),
    ] {
        let children = &shape["properties"]["children"];
        assert_eq!(children["maxItems"], 2);
        let child = children["items"]["$ref"].as_str().unwrap();
        let recursive = document.pointer(child.strip_prefix('#').unwrap()).unwrap();
        assert_eq!(recursive["properties"]["children"]["items"]["$ref"], child);
        let detail = recursive["properties"]["detail"]["$ref"].as_str().unwrap();
        let variants = document.pointer(detail.strip_prefix('#').unwrap()).unwrap();
        assert_eq!(variants["anyOf"].as_array().unwrap().len(), 2);
    }
    for row in &rows[11..] {
        assert_eq!(row["result"]["isError"], true, "{row}");
    }
    assert_eq!(rows[2]["result"]["structuredContent"], audit);
    for row in &rows[3..9] {
        assert_eq!(row["result"]["isError"], true, "{row}");
    }
    assert_eq!(rows[9]["error"]["code"], -32602);
    assert_eq!(rows[10]["result"], json!({}));
}
