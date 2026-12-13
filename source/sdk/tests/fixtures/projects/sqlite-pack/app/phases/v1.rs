//! First contract: create the database, round trip every operation and leave rows behind.

use fixture_storage::entities::{blog_author as authors, blog_comment as comments, blog_post as posts};
use fixture_storage::Database;
use fixture_types::models::{
    BlogAt, BlogAuthor, BlogComment, BlogCount, BlogFlag, BlogId, BlogName, BlogPost, BlogStatus,
};
use fixture_types::time::OffsetDateTime;
use fixture_types::uuid::Uuid;

fn id(number: u128) -> BlogId {
    BlogId::new(Uuid::from_u128(number))
}

fn name(text: &str) -> BlogName {
    BlogName::new(text.into()).expect("a valid name")
}

fn count(number: i64) -> BlogCount {
    BlogCount::new(number).expect("a valid count")
}

fn post(number: u128, title: &str) -> BlogPost {
    BlogPost {
        author_id: id(1),
        id: id(number),
        labels: vec![name("rust"), name("it's")],
        likes: count(1),
        pinned: BlogFlag::new(true),
        published_at: Some(Some(BlogAt::new(OffsetDateTime::UNIX_EPOCH))),
        status: BlogStatus::Live,
        title: name(title),
        views: count(2),
    }
}

fn comment(author: u128) -> BlogComment {
    BlogComment {
        author_id: id(author),
        number: count(1),
        post_id: id(10),
        reply_to: None,
    }
}

#[tokio::test]
async fn round_trips_and_constraints() {
    let db = Database::open(std::env::var("FIXTURE_DB").expect("FIXTURE_DB"))
        .await
        .expect("the database is created");
    let author = BlogAuthor {
        id: id(1),
        name: name("Ada"),
        posts: Vec::new(),
    };
    authors::insert(&db, author.clone()).await.expect("author");
    posts::insert(&db, post(10, "First")).await.expect("post");

    let stored = posts::get(&db, id(10)).await.expect("read").expect("present");
    assert_eq!(stored.title, name("First"));
    assert_eq!(stored.labels, post(10, "First").labels);
    assert_eq!(stored.pinned, BlogFlag::new(true));
    assert_eq!(stored.published_at, post(10, "First").published_at);
    assert_eq!(stored.status, BlogStatus::Live);
    assert!(authors::get(&db, id(1)).await.expect("read").expect("present").posts.is_empty());

    let mut changed = post(10, "Changed");
    changed.published_at = None;
    assert!(posts::update(&db, changed.clone()).await.expect("update"));
    let stored = posts::get(&db, id(10)).await.expect("read").expect("present");
    assert_eq!((stored.title, stored.published_at), (name("Changed"), None));
    assert!(!posts::update(&db, post(99, "Missing")).await.expect("update"));

    // Partial unique index: only live posts need distinct titles.
    assert!(posts::insert(&db, post(11, "Changed")).await.is_err());
    let mut draft = post(11, "Changed");
    draft.status = BlogStatus::Draft;
    posts::insert(&db, draft).await.expect("a draft may repeat a title");
    // Invariant, foreign key and composite reference.
    let mut unseen = post(12, "Unseen");
    unseen.likes = count(3);
    assert!(posts::insert(&db, unseen).await.is_err());
    let mut orphan = post(13, "Orphan");
    orphan.author_id = id(9);
    assert!(posts::insert(&db, orphan).await.is_err());
    assert!(comments::insert(&db, comment(9)).await.is_err());
    comments::insert(&db, comment(1)).await.expect("comment");
    assert_eq!(comments::list(&db, 10, 0).await.expect("list").len(), 1);
    assert!(comments::get(&db, id(10), count(1)).await.expect("read").is_some());

    assert_eq!(posts::list(&db, 1, 1).await.expect("list").len(), 1);
    assert!(posts::delete(&db, id(11)).await.expect("delete"));
    assert!(!posts::delete(&db, id(11)).await.expect("delete"));

    // A transaction that fails leaves nothing behind.
    let failed = db
        .call(|connection| {
            let transaction = connection.transaction()?;
            posts::insert_in(&transaction, &post(20, "Twice"))?;
            posts::insert_in(&transaction, &post(20, "Twice"))?;
            transaction.commit()?;
            Ok(())
        })
        .await;
    assert!(failed.is_err());
    assert!(posts::get(&db, id(20)).await.expect("read").is_none());
}
