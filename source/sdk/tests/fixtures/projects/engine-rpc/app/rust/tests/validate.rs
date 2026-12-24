//! Spawns the Engine over stdio and drives it with the generated types.

use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};

use dryv_jsonrpc_runtime::ClientConfig;
use engine_client::client::Client;
use engine_types::models::{
    EngineBase64, EngineBinaryFile, EngineContent, EngineFile, EngineGenerateRequest,
    EngineComparisonRequest, EnginePlanRequest, EngineProject, EngineText, EngineTextFile, EngineValidateRequest,
    EngineEnvironmentCapabilities, EngineEnvironmentReport, EnginePrepareRequest,
    EnginePrepareState, EngineWorkspace, EngineEnvironmentOperation, EngineEnvironmentRequirement, EngineBuildRequest, EngineIngestRequest,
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
            build_id: None,
            source_builds: None,
            project: project(sample()),
        })
        .await
        .expect("validate");
    assert!(*valid.valid.get(), "{:?}", valid.diagnostics);

    let invalid = client
        .validate(EngineValidateRequest {
            request_id: text("invalid"),
            build_id: None,
            source_builds: None,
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
                    operations: vec![EngineEnvironmentOperation::PackageInspect],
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
        matches!(
            prepared.requirements.first(),
            Some(EngineEnvironmentRequirement::Inspect(_))
        ),
        "{:?}",
        prepared.diagnostics
    );
    assert!(
        !prepared.requirements.is_empty() || !prepared.diagnostics.is_empty(),
        "it says why"
    );
    println!("{}", serde_json::to_string(&prepared).expect("json"));

    let plan = client
        .plan(EnginePlanRequest {
            request_id: text("plan"),
            build_id: None,
            source_builds: None,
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
            build_id: None,
            source_builds: None,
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
            build_id: None,
            source_builds: None,
            project: project(sample()),
            previous_trace: Some(generated.trace.clone()),
        })
        .await
        .expect("generate again");
    assert!(*again.success.get(), "{:?}", again.diagnostics);
    assert!(again.change_analysis.is_some());
    assert!(*events.lock().expect("lock") > 0, "artifacts were announced");

    let providers = client.renderers().await.expect("renderer discovery");
    assert!(providers.configured.iter().any(|name| name.get() == "jinja"));
    assert!(providers.connected.iter().any(|server| *server.ready.get()));
    check_pack_failures(&client).await;
    check_large_comparison(&client).await;
    build_and_render(&client, "python", "author.py").await;
    build_and_render(&client, "typescript", "author.ts").await;
    client.close().await;
}

/// An authored project rendered by the quickstart pack.
fn authored(kind: &str, entrypoint: &str, source: &str) -> Vec<EngineFile> {
    let mut files: Vec<EngineFile> = sample()
        .into_iter()
        .filter(|file| {
            matches!(file, EngineFile::Text(file) if file.path.get().starts_with("packs/"))
        })
        .collect();
    let usage = std::fs::read_to_string(
        PathBuf::from(std::env::var("SAMPLE_PROJECT").expect("SAMPLE_PROJECT")).join("dryv.yaml"),
    )
    .expect("dryv.yaml")
    .replace(
        "{ type: ir, path: dryv.ir.yaml }",
        &format!("{{ type: {kind}, path: contracts, entrypoint: {entrypoint} }}"),
    );
    for (path, content) in [
        ("dryv.yaml".to_owned(), usage),
        (format!("contracts/{entrypoint}"), source.to_owned()),
    ] {
        files.push(EngineFile::Text(EngineTextFile {
            path: text(&path),
            content: EngineContent::new(content),
        }));
    }
    files
}

/// Runs a compiler the way a client does: one request in, one frame per line out.
fn compile(command: &str, build_id: &str, entrypoint: &Path) -> Vec<EngineText> {
    let mut parts = command.split(' ');
    let mut child = Command::new(parts.next().expect("executable"))
        .args(parts)
        .arg("stdio")
        .current_dir(entrypoint.parent().expect("directory"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .expect("the compiler starts");
    let request = serde_json::json!({
        "type": "compile-request",
        "session_id": build_id,
        "entrypoint": entrypoint,
        "protocol_versions": ["dryv.authoring/v1alpha1"],
        "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        "batch_size": 64,
    });
    let mut input = child.stdin.take().expect("stdin");
    writeln!(input, "{request}").expect("request");
    drop(input);
    let output = child.wait_with_output().expect("compiled");
    assert!(output.status.success(), "{command} failed");
    String::from_utf8(output.stdout)
        .expect("utf-8")
        .lines()
        .filter(|line| !line.trim().is_empty())
        .map(text)
        .collect()
}

async fn build_and_render(client: &Client, language: &str, entrypoint: &str) {
    let variable = language.to_uppercase();
    let compiler = std::env::var(format!("{variable}_COMPILER")).expect("compiler");
    let path = PathBuf::from(std::env::var(format!("{variable}_SOURCE")).expect("source"));
    let source = std::fs::read_to_string(&path).expect("source");
    let project = || project(authored(language, entrypoint, &source));
    let build_id = format!("build-{language}");
    let ingest = |frames| EngineIngestRequest {
        build_id: text(&build_id),
        frames,
    };
    let build = || EngineBuildRequest {
        build_id: text(&build_id),
    };
    let validate = || EngineValidateRequest {
        request_id: text("authored"),
        build_id: Some(text(&build_id)),
        source_builds: None,
        project: project(),
    };
    let frames = compile(&compiler, &build_id, &path);

    // Unfinished, cancelled and invalid streams leave nothing to use.
    client.ingest(ingest(frames[..1].to_vec())).await.expect("first frame");
    assert!(client.validate(validate()).await.is_err(), "unfinished");
    client.discard(build()).await.expect("cancel");
    assert!(client.finalize(build()).await.is_err(), "cancelled");
    client.ingest(ingest(frames[..1].to_vec())).await.expect("first frame");
    assert!(client.ingest(ingest(vec![text("{}")])).await.is_err(), "invalid");
    assert!(client.finalize(build()).await.is_err(), "dropped");

    client.ingest(ingest(frames)).await.expect("ingest");
    let finalized = client.finalize(build()).await.expect("finalize");
    assert!(finalized.digest.get().starts_with("sha256:"));

    let exported = client.export(build()).await.expect("canonical document");
    let ir: serde_json::Value = serde_json::from_str(exported.document.get()).expect("canonical JSON");
    assert_eq!(ir["version"], "dryv.ir/v1alpha1");
    // One compile serves validate, plan and generate.
    let valid = client.validate(validate()).await.expect("validate");
    assert!(*valid.valid.get(), "{:?}", valid.diagnostics);
    let plan = client
        .plan(EnginePlanRequest {
            request_id: text("authored"),
            build_id: Some(text(&build_id)),
            source_builds: None,
            project: project(),
        })
        .await
        .expect("plan");
    assert!(*plan.success.get(), "{:?}", plan.diagnostics);
    let generated = client
        .generate(EngineGenerateRequest {
            request_id: text("authored"),
            build_id: Some(text(&build_id)),
            source_builds: None,
            project: project(),
            previous_trace: None,
        })
        .await
        .expect("generate");
    assert!(*generated.success.get(), "{:?}", generated.diagnostics);
    assert!(!generated.artifacts.is_empty(), "{language} rendered nothing");

    client.discard(build()).await.expect("discard");
    assert!(client.validate(validate()).await.is_err(), "discarded");
    assert!(client.export(build()).await.is_err());
}


async fn check_pack_failures(client: &Client) {
    for syntax in [true, false] {
        let mut files = sample();
        for file in &mut files {
            if let EngineFile::Text(file) = file {
                if syntax && file.path.get().ends_with(".j2") {
                    file.content = EngineContent::new("{% if %}".to_owned());
                } else if !syntax && file.path.get().ends_with("dryv.pack.yaml") {
                    file.content = EngineContent::new(file.content.get().replace("jinja", "unknown"));
                }
            }
        }
        let validate = client.validate(EngineValidateRequest {
            project: project(files.clone()), request_id: text("inspect"),
            build_id: None, source_builds: None,
        }).await.expect("diagnostic response");
        assert!(!*validate.valid.get());
        let generated = client.generate(EngineGenerateRequest {
            project: project(files), request_id: text("broken"),
            build_id: None, source_builds: None, previous_trace: None,
        }).await.expect("diagnostic response");
        assert!(!*generated.success.get());
        for finding in [&validate.diagnostics[0], &generated.diagnostics[0]] {
            assert!(finding.message.get().contains(if syntax { "line 1" } else { "unknown" }));
            assert!(finding.message.get().contains("packs/validation/"));
        }
    }
}

async fn check_large_comparison(client: &Client) {
    let mut files = sample();
    for file in &mut files {
        if let EngineFile::Text(file) = file {
            if file.path.get() == "dryv.ir.yaml" {
                let schemas: String = (0..1598).map(|i|
                    format!("  users.Record{i}: {{group: {{$ref: '#/groups/users'}}}}\n")
                ).collect();
                file.content = EngineContent::new(file.content.get().replace("operations:", &format!("{schemas}operations:")));
            }
        }
    }
    let comparison = |previous| EngineComparisonRequest {
        request: EnginePlanRequest {
            request_id: text("inspect"), project: project(files.clone()),
            build_id: None, source_builds: None,
        }, previous,
    };
    let first = client.compare(comparison(None)).await.expect("baseline");
    assert!(*first.success.get(), "{:?}", first.diagnostics);
    let id = first.trace_id.expect("trace id");
    let second = client.compare(comparison(Some(id.clone()))).await.expect("compare");
    assert!(*second.success.get(), "{:?}", second.diagnostics);
    assert!(second.change_analysis.expect("comparison").effects.is_empty());
    assert!(client.compare(comparison(Some(id))).await.is_err());
}
