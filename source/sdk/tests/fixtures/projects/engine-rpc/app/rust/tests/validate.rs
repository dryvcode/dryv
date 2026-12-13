//! Spawns the Engine over stdio and drives it with the generated types.

use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use dryv_jsonrpc_runtime::ClientConfig;
use engine_client::client::Client;
use engine_types::models::{
    EngineBase64, EngineBinaryFile, EngineContent, EngineFile, EngineGenerateRequest,
    EnginePlanRequest, EngineProject, EngineText, EngineTextFile, EngineValidateRequest,
    EngineEnvironmentCapabilities, EngineEnvironmentReport, EnginePrepareRequest,
    EnginePrepareState, EngineWorkspace,
};

/// Every file of the sample project, plus a binary one.
fn sample() -> Vec<EngineFile> {
    let root = PathBuf::from(std::env::var("SAMPLE_PROJECT").expect("SAMPLE_PROJECT"));
    let mut pending = vec![root.clone()];
    let mut files = vec![EngineFile::Binary(EngineBinaryFile {
        path: text("logo.bin"),
        content: EngineBase64::new("AP8=".to_owned()).expect("base64"),
    })];
    while let Some(directory) = pending.pop() {
        for entry in std::fs::read_dir(directory).expect("sample") {
            let path = entry.expect("entry").path();
            if path.is_dir() {
                pending.push(path);
                continue;
            }
            let relative = path.strip_prefix(&root).expect("inside");
            files.push(EngineFile::Text(EngineTextFile {
                path: text(relative.to_str().expect("utf-8")),
                content: EngineContent::new(std::fs::read_to_string(&path).expect("read")),
            }));
        }
    }
    files
}

fn text(value: &str) -> EngineText {
    EngineText::new(value.to_owned()).expect("not empty")
}

fn project(files: Vec<EngineFile>) -> EngineProject {
    EngineProject {
        authoring_locations: None,
        entrypoint: text("dryv.yaml"),
        workspace: EngineWorkspace { files },
    }
}

const AUTHORED: &str = "version: dryv/v1alpha1
sources:
  authoring:
    model: { type: python, path: dryv/contracts, entrypoint: main.py }
destinations:
  app: { path: generated }
authoring:
  source: { $ref: '#/sources/authoring/model' }
";

#[tokio::test]
async fn drives_the_engine_over_stdio() {
    let python = std::env::var("ENGINE_PYTHON").expect("ENGINE_PYTHON");
    let server = std::env::var("ENGINE_SERVER").expect("ENGINE_SERVER");
    let client = Client::spawn(&python, &[server], ClientConfig::default())
        .await
        .expect("the Engine starts");

    let valid = client
        .validate(EngineValidateRequest {
            request_id: text("validate"),
            project: project(sample()),
        })
        .await
        .expect("validate");
    assert!(*valid.valid.get(), "{:?}", valid.diagnostics);

    let invalid = client
        .validate(EngineValidateRequest {
            request_id: text("invalid"),
            project: project(vec![EngineFile::Text(EngineTextFile {
                path: text("dryv.yaml"),
                content: EngineContent::new("version: dryv/v1alpha1\n".to_owned()),
            })]),
        })
        .await
        .expect("validate");
    assert!(!*invalid.valid.get());
    assert!(!invalid.diagnostics.is_empty());

    // An authored source: the Engine says what the machine has to provide first.
    let prepared = client
        .prepare(EnginePrepareRequest {
            request_id: text("prepare"),
            project: project(vec![EngineFile::Text(EngineTextFile {
                path: text("dryv.yaml"),
                content: EngineContent::new(AUTHORED.to_owned()),
            })]),
            environment: EngineEnvironmentReport {
                session_id: text("session"),
                build_id: text("build"),
                capabilities: EngineEnvironmentCapabilities {
                    protocol_version: text("dryv.environment/v1alpha1"),
                    operations: vec![],
                },
                packages: vec![],
                executables: vec![],
                providers: vec![],
            },
        })
        .await
        .expect("prepare");
    assert_ne!(prepared.state, EnginePrepareState::Ready);
    assert!(
        !prepared.requirements.is_empty() || !prepared.diagnostics.is_empty(),
        "it says why"
    );
    println!("{}", serde_json::to_string(&prepared).expect("json"));

    let plan = client
        .plan(EnginePlanRequest {
            request_id: text("plan"),
            project: project(sample()),
        })
        .await
        .expect("plan");
    assert!(*plan.success.get(), "{:?}", plan.diagnostics);
    assert!(!plan.artifacts.is_empty());

    let events = Arc::new(Mutex::new(0));
    let seen = Arc::clone(&events);
    let _subscription = client.on_artifact_generated(move |_| {
        *seen.lock().expect("lock") += 1;
    });
    let generated = client
        .generate(EngineGenerateRequest {
            request_id: text("generate"),
            project: project(sample()),
            previous_trace: None,
        })
        .await
        .expect("generate");
    assert!(*generated.success.get(), "{:?}", generated.diagnostics);
    assert_eq!(generated.artifacts.len(), plan.artifacts.len());

    // The trace goes back in, as it does on the next run.
    let again = client
        .generate(EngineGenerateRequest {
            request_id: text("again"),
            project: project(sample()),
            previous_trace: Some(generated.trace.clone()),
        })
        .await
        .expect("generate again");
    assert!(*again.success.get(), "{:?}", again.diagnostics);
    assert!(again.change_analysis.is_some());
    assert!(*events.lock().expect("lock") > 0, "artifacts were announced");
    client.close().await;
}
