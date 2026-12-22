#![cfg(test)]

use reqwest::{
    multipart::{Form, Part},
    StatusCode,
};
use std::sync::{
    atomic::{AtomicUsize, Ordering::SeqCst},
    Arc,
};
use upload_api::{
    http::Upload,
    models::AppPicture,
    routers::{build_app_files_router, AppFilesService},
    ApiError,
};
use upload_client::app::files::{replace as app_replace, upload as app_upload, ReplaceInput};

const DATA: &[u8] = &[0, 255, 13, 10, 4];

#[derive(Default)]
struct Files(AtomicUsize);

#[async_trait::async_trait]
impl AppFilesService for Files {
    async fn upload(&self, input: AppPicture) -> Result<(), ApiError> {
        assert_eq!(input.title.as_deref(), Some("夏"));
        let debug = format!("{input:?}");
        assert!(debug.contains("[redacted]"));
        assert!(!debug.contains('夏'));
        let extras = input.extras.unwrap();
        assert_eq!(extras.len(), 2);
        assert!(extras.iter().all(|upload| upload.bytes == DATA));
        self.record(input.photo)
    }

    async fn replace(&self, image: Upload, revision: Option<String>) -> Result<(), ApiError> {
        if revision.as_deref() != Some("v1") {
            return Err(ApiError::new(
                StatusCode::PRECONDITION_FAILED,
                "stale revision",
            ));
        }
        self.record(image)
    }
}

impl Files {
    fn record(&self, image: Upload) -> Result<(), ApiError> {
        assert_eq!(image.bytes, DATA);
        assert_eq!(image.media_type, "image/png");
        self.0.fetch_add(1, SeqCst);
        Ok(())
    }
}

async fn serve() -> (Arc<Files>, String) {
    let files = Arc::new(Files::default());
    let router = build_app_files_router(files.clone());
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
    (files, url)
}

#[tokio::test]
async fn clients_send_bytes_and_typed_multipart_fields() {
    let (files, url) = serve().await;
    let client = upload_client::Client::new(&url);
    let image = upload_client::Upload {
        media_type: "image/png".into(),
        bytes: DATA.to_vec(),
    };
    app_upload(
        &client,
        upload_client::AppPicture {
            photo: image.clone(),
            extras: Some(vec![image.clone(), image.clone()]),
            title: Some("夏".into()),
        },
    )
    .await
    .unwrap();
    let stale = app_replace(
        &client,
        ReplaceInput {
            image: image.clone(),
            revision: Some("v0".into()),
        },
    )
    .await
    .unwrap_err();
    assert_eq!(stale.status, Some(StatusCode::PRECONDITION_FAILED));
    app_replace(
        &client,
        ReplaceInput {
            image,
            revision: Some("v1".into()),
        },
    )
    .await
    .unwrap();
    let status = tokio::process::Command::new("bun")
        .arg("../typescript/client.ts")
        .arg(url)
        .status()
        .await
        .unwrap();
    assert!(status.success());
    assert_eq!(files.0.load(SeqCst), 4);
}

#[tokio::test]
async fn invalid_requests_never_reach_the_service() {
    let (files, url) = serve().await;
    let client = reqwest::Client::new();
    let path = format!("{url}/v1/files/uploads");
    for tag in ["v1", "W/\"v1\"", "\"v1\", \"v2\""] {
        let response = client
            .put(&path)
            .header("If-Match", tag)
            .header("Content-Type", "image/png")
            .body(DATA)
            .send()
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::BAD_REQUEST);
    }
    let file = || Part::bytes(DATA).mime_str("image/png").unwrap();
    for (form, status) in [
        (
            Form::new().part("attachment", file()).part("extra", file()),
            StatusCode::BAD_REQUEST,
        ),
        (
            Form::new()
                .part("attachment", file())
                .part("extra", file())
                .part("extra", file())
                .part("extra", file()),
            StatusCode::BAD_REQUEST,
        ),
        (
            Form::new().text("caption", "missing"),
            StatusCode::BAD_REQUEST,
        ),
        (
            Form::new()
                .part("attachment", file())
                .part("attachment", file()),
            StatusCode::BAD_REQUEST,
        ),
        (
            Form::new()
                .part("attachment", file())
                .text("unexpected", ""),
            StatusCode::BAD_REQUEST,
        ),
        (
            Form::new().part("attachment", Part::bytes(DATA)),
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
        ),
        (
            Form::new().part(
                "attachment",
                Part::bytes(DATA).mime_str("text/plain").unwrap(),
            ),
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
        ),
        (
            Form::new().part(
                "attachment",
                Part::bytes(vec![0; 6]).mime_str("application/pdf").unwrap(),
            ),
            StatusCode::PAYLOAD_TOO_LARGE,
        ),
    ] {
        let response = client.post(&path).multipart(form).send().await.unwrap();
        assert_eq!(response.status(), status);
    }
    for (media, status) in [
        ("image/png", StatusCode::PAYLOAD_TOO_LARGE),
        ("text/plain", StatusCode::UNSUPPORTED_MEDIA_TYPE),
        ("image/*", StatusCode::UNSUPPORTED_MEDIA_TYPE),
    ] {
        let response = client
            .put(&path)
            .header("Content-Type", media)
            .body(vec![
                0u8;
                if status == StatusCode::PAYLOAD_TOO_LARGE {
                    6
                } else {
                    5
                }
            ])
            .send()
            .await
            .unwrap();
        assert_eq!(response.status(), status);
    }
    assert_eq!(files.0.load(SeqCst), 0);
}
