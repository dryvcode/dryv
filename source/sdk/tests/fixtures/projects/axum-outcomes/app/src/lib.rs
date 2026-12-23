//! One operation can return two different payloads and a bodyless redirect.
#[cfg(test)]
mod tests {
    use answer_api::routers::{build_desk_tickets_router, DeskTicketsService};
    use answer_client::desk::tickets::{follow, FollowResponse};
    use answer_types::models::{DeskJob, DeskReceipt, DeskRedirect, DeskResult, DeskText};
    use std::sync::Arc;

    struct Service(DeskResult);

    #[async_trait::async_trait]
    impl DeskTicketsService for Service {
        async fn follow(&self) -> Result<DeskResult, answer_api::ApiError> {
            Ok(self.0.clone())
        }
    }

    async fn serve(result: DeskResult) -> (String, tokio::task::JoinHandle<()>) {
        let router = build_desk_tickets_router(Arc::new(Service(result)));
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        let handle = tokio::spawn(async move { axum::serve(listener, router).await.unwrap() });
        (url, handle)
    }

    #[tokio::test(flavor = "multi_thread", worker_threads = 2)]
    async fn status_selects_the_wire_payload() {
        for (value, status, expected) in [
            (
                DeskResult::Ready(DeskReceipt {
                    id: DeskText::new("one".into()),
                }),
                200,
                r#"{"id":"one"}"#,
            ),
            (
                DeskResult::Pending(DeskJob {
                    ticket: DeskText::new("two".into()),
                }),
                202,
                r#"{"ticket":"two"}"#,
            ),
            (
                DeskResult::Moved(DeskRedirect {
                    next_url: DeskText::new("/another".into()),
                }),
                307,
                "",
            ),
        ] {
            let (url, server) = serve(value.clone()).await;
            let raw = reqwest::Client::builder()
                .redirect(reqwest::redirect::Policy::none())
                .build()
                .unwrap()
                .get(format!("{url}/follow"))
                .send()
                .await
                .unwrap();
            assert_eq!(raw.status().as_u16(), status);
            assert_eq!(raw.headers().contains_key("location"), status == 307);
            assert_eq!(raw.text().await.unwrap(), expected);
            let result = follow(&answer_client::Client::new(&url)).await.unwrap();
            match (status, result) {
                (200, FollowResponse::Ready { body, .. })
                | (202, FollowResponse::Pending { body, .. }) => assert_eq!(body, value),
                (307, FollowResponse::Moved { headers }) => {
                    assert_eq!(headers["location"], "/another");
                    assert_eq!(headers["cache-control"], "no-store");
                }
                _ => panic!("unexpected response for status {status}"),
            }
            // Exercise the generated fetch client against the same live router as reqwest.
            let web = std::process::Command::new("bun")
                .current_dir("generated/web")
                .env("URL_UNDER_TEST", &url)
                .env("EXPECTED_STATUS", status.to_string())
                .env("EXPECTED_PAYLOAD", expected)
                .args(["-e", include_str!("outcomes.js")])
                .status()
                .unwrap();
            assert!(web.success());
            server.abort();
        }
    }
}

#[cfg(test)]
mod parity;

#[cfg(test)]
mod page;
