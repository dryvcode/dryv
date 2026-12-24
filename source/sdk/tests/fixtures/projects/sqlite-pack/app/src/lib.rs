//! Single application-owned traversal used by the generated delegate and direct calls.
use fixture_server::{
    runtime::{RpcError, RpcResult},
    DeclaredFailure,
};
use fixture_storage::{
    entities::{blog::post as posts, blog::revision as revisions},
    store::Direction,
    Database,
};
use fixture_types::models::{BlogBatch, BlogPosition, BlogStatus, BlogWindow};
use posts::{ByAuthorIdStatusOrderByViews as Filter, ByAuthorIdStatusOrderByViewsKey as Anchor};

pub async fn browse(db: &Database, input: BlogWindow) -> RpcResult<BlogBatch> {
    let page = db
        .call(move |connection| {
            let tx = connection.transaction()?;
            let Some(version) = revisions::get_in(&tx, &input.author)? else {
                return Ok(None);
            };
            if input
                .after
                .as_ref()
                .is_some_and(|key| key.revision != version.version)
            {
                return Ok(None);
            }
            let anchor = input.after.map(|key| Anchor {
                views: key.views,
                id: key.id,
            });
            let filter = Filter {
                author_id: input.author,
                status: BlogStatus::Live,
            };
            let mut rows = filter.seek_in(
                &tx,
                anchor.as_ref(),
                Direction::Forward,
                std::num::NonZeroU32::new(3).unwrap(),
            )?;
            let next = if rows.len() > 2 {
                rows.truncate(2);
                rows.last().map(|row| BlogPosition {
                    id: row.id.clone(),
                    views: row.views.clone(),
                    revision: version.version,
                })
            } else {
                None
            };
            let ids = rows.into_iter().map(|row| row.id).collect();
            tx.commit()?;
            Ok(Some(BlogBatch { ids, next }))
        })
        .await
        .map_err(|_| RpcError::internal("Storage unavailable"))?;
    page.ok_or_else(|| DeclaredFailure::BlogStale.into())
}
