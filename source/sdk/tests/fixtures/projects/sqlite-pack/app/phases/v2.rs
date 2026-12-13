//! Changed contract: the same file is upgraded in place and keeps its rows.

use fixture_storage::entities::{blog_comment as comments, blog_post as posts};
use fixture_storage::{Database, Error};
use fixture_types::models::{BlogCount, BlogId, BlogName, BlogStatus};
use fixture_types::uuid::Uuid;

fn id(number: u128) -> BlogId {
    BlogId::new(Uuid::from_u128(number))
}

#[tokio::test]
async fn upgrades_and_keeps_the_data() {
    let path = std::env::var("FIXTURE_DB").expect("FIXTURE_DB");
    let db = Database::open(&path).await.expect("the database is upgraded");
    let mut stored = posts::get(&db, id(10)).await.expect("read").expect("kept");
    assert_eq!(stored.title, BlogName::new("Changed".into()).expect("name"));
    assert_eq!(stored.rating, BlogCount::new(3).expect("count"));
    assert_eq!(stored.subtitle, None);
    // The rebuild of posts did not cascade to or detach the comments.
    assert_eq!(comments::list(&db, 10, 0).await.expect("list").len(), 1);

    stored.status = BlogStatus::Archived;
    assert!(posts::update(&db, stored).await.expect("the new enum value is accepted"));

    // Opening again changes nothing.
    Database::open(&path).await.expect("reopen");

    // A column the contract does not know would be lost by the next rebuild, so it is refused.
    db.call(|connection| {
        connection.execute_batch(
            "ALTER TABLE authors ADD COLUMN extra TEXT; \
             UPDATE _dryv_tables SET body = '' WHERE name = 'authors';",
        )?;
        Ok(())
    })
    .await
    .expect("drift");
    assert!(matches!(Database::open(&path).await, Err(Error::Migration(_))));
    let authors: i64 = db
        .call(|connection| {
            Ok(connection.query_row("SELECT count(*) FROM authors", [], |row| row.get(0))?)
        })
        .await
        .expect("count");
    assert_eq!(authors, 1);
}
