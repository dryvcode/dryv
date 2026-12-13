//! Spawns the Engine over stdio and calls `engine.validate` with the generated types.

use dryv_jsonrpc_runtime::ClientConfig;
use engine_client::client::{Client, ValidateParams};
use engine_types::models::{
    EngineContent, EngineFile, EngineProject, EngineText, EngineTextFile, EngineValidateRequest,
    EngineWorkspace,
};

fn project(document: &str) -> ValidateParams {
    let file = |path: &str, content: &str| {
        EngineFile::Text(EngineTextFile {
            path: EngineText::new(path.to_owned()).expect("path"),
            content: EngineContent::new(content.to_owned()),
        })
    };
    EngineValidateRequest {
        request_id: EngineText::new("proof".to_owned()).expect("id"),
        project: EngineProject {
            authoring_locations: None,
            entrypoint: EngineText::new("dryv.yaml".to_owned()).expect("entrypoint"),
            workspace: EngineWorkspace {
                files: vec![
                    file(
                        "dryv.yaml",
                        "version: dryv/v1alpha1\nsources:\n  authoring:\n    main: { type: ir, path: dryv.ir.yaml }\ndestinations:\n  app: { path: generated }\nauthoring:\n  source: { $ref: \"#/sources/authoring/main\" }\n",
                    ),
                    file("dryv.ir.yaml", document),
                ],
            },
        },
    }
}

#[tokio::test]
async fn validates_over_stdio() {
    let python = std::env::var("ENGINE_PYTHON").expect("ENGINE_PYTHON");
    let server = std::env::var("ENGINE_SERVER").expect("ENGINE_SERVER");
    let client = Client::spawn(&python, &[server], ClientConfig::default())
        .await
        .expect("the Engine starts");

    let valid = client
        .validate(project(
            "version: dryv.ir/v1alpha1\nkey: proof\ninfo: { title: Proof, version: \"1\" }\n",
        ))
        .await
        .expect("validate");
    println!("{}", serde_json::to_string(&valid).expect("json"));
    assert!(*valid.valid.get());

    let invalid = client
        .validate(project("version: dryv.ir/v1alpha1\n"))
        .await
        .expect("validate");
    println!("{}", serde_json::to_string(&invalid).expect("json"));
    assert!(!*invalid.valid.get());
    assert!(!invalid.diagnostics.is_empty());
    client.close().await;
}
