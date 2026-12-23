//! A custom source owns the positions. Generated contracts own size limits and value types.
use answer_api::routers::{browse_page_limit, build_desk_catalog_router, DeskCatalogService};
use answer_client::desk::catalog::browse;
use answer_types::models::{
    DeskAsk, DeskJob, DeskPage, DeskReceipt, DeskResult, DeskText, DeskVersion,
};
use std::sync::Arc;

struct Catalog;

fn text(value: &str) -> DeskText {
    DeskText::new(value.to_owned())
}

#[async_trait::async_trait]
impl DeskCatalogService for Catalog {
    async fn browse(&self, input: DeskAsk) -> Result<DeskPage, answer_api::ApiError> {
        let size = browse_page_limit(&input.limit)?.unwrap() as usize;
        let rows = [
            ("a", DeskResult::Ready(DeskReceipt { id: text("a") })),
            ("b", DeskResult::Pending(DeskJob { ticket: text("b") })),
            ("c", DeskResult::Ready(DeskReceipt { id: text("c") })),
        ];
        let start = match input.after {
            None => 0,
            Some(cursor) => {
                rows.iter()
                    .position(|(key, _)| *key == cursor.get())
                    .ok_or_else(|| answer_api::ApiError::bad_request("Unknown position"))?
                    + 1
            }
        };
        let end = (start + size).min(rows.len());
        Ok(DeskPage {
            items: rows[start..end]
                .iter()
                .map(|(_, item)| item.clone())
                .collect(),
            next: (end < rows.len()).then(|| text(rows[end - 1].0)),
        })
    }
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn heterogeneous_pages() {
    let api = build_desk_catalog_router(Arc::new(Catalog));
    let socket = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", socket.local_addr().unwrap());
    let server = tokio::spawn(async move { axum::serve(socket, api).await.unwrap() });
    let client = answer_client::Client::new(&url);
    let ask = |limit: Option<i64>, after| DeskAsk {
        limit: limit.map(DeskVersion::new),
        after,
    };
    let page = browse(&client, ask(None, None)).await.unwrap();
    assert!(matches!(
        &page.items[..],
        [DeskResult::Ready(_), DeskResult::Pending(_)]
    ));
    assert_eq!(page.next, Some(text("b")));
    let last = browse(&client, ask(None, page.next)).await.unwrap();
    assert_eq!(
        last.items,
        [DeskResult::Ready(DeskReceipt { id: text("c") })]
    );
    assert!(last.next.is_none());
    assert_eq!(
        browse(&client, ask(Some(3), None))
            .await
            .unwrap()
            .items
            .len(),
        3
    );
    for invalid in [0, -1, 4] {
        assert!(Catalog.browse(ask(Some(invalid), None)).await.is_err());
        assert_eq!(
            browse(&client, ask(Some(invalid), None))
                .await
                .unwrap_err()
                .status
                .unwrap()
                .as_u16(),
            422
        );
    }
    let status = std::process::Command::new("bun")
        .current_dir("generated/web")
        .env("URL_UNDER_TEST", &url)
        .args(["-e", include_str!("page.js")])
        .status()
        .unwrap();
    assert!(status.success());
    server.abort();
}
