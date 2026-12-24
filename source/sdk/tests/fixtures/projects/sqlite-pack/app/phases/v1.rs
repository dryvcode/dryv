//! First contract: create the database, round trip every operation and leave rows behind.

use fixture_storage::entities::{
    blog::author as authors, blog::booking as bookings, blog::category as categories,
    blog::comment as comments, blog::post as posts,
};
use fixture_storage::Database;
use fixture_types::models::{
    BlogAt, BlogAuthor, BlogBooking, BlogCategory, BlogComment, BlogCount, BlogFlag, BlogId,
    BlogName, BlogPost, BlogStatus,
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

fn at(text: &str) -> BlogAt {
    let format = &fixture_types::time::format_description::well_known::Rfc3339;
    BlogAt::new(OffsetDateTime::parse(text, format).expect("an instant"))
}

fn booking(number: u128, room: &str, starts: &str, ends: Option<&str>) -> BlogBooking {
    BlogBooking {
        ends_at: ends.map(|text| Some(at(text))),
        id: id(number),
        room: name(room),
        starts_at: at(starts),
        status: BlogStatus::Live,
    }
}

fn category(number: u128, parent: Option<u128>) -> BlogCategory {
    BlogCategory {
        id: id(number),
        parent_id: parent.map(id),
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

    // Seek past a composite key without scanning or depending on the anchor row.
    use fixture_storage::store::Direction::{Forward, Reverse};
    use std::num::NonZeroU32;
    let two = NonZeroU32::new(2).unwrap();
    db.call(move |connection| {
        let tx = connection.transaction()?;
        for number in 2..=1000 {
            comments::insert_in(&tx, &BlogComment { number: count(number), ..comment(1) })?;
        }
        let anchor = comments::Key { post_id: id(10), number: count(500) };
        assert!(comments::delete_in(&tx, &anchor.post_id, &anchor.number)?);
        for (direction, expected) in [(Forward, [501,502]),(Reverse, [499,498])] {
            let rows = comments::seek_in(&tx, Some(&anchor), direction, two)?;
            assert_eq!(rows.into_iter().map(|row| row.number).collect::<Vec<_>>(), expected.map(count));
            let sql = fixture_storage::schema::BLOG_COMMENT.seek_sql(direction, true);
            let plan: String = tx.query_row(&format!("EXPLAIN QUERY PLAN {sql}"),
                fixture_storage::rusqlite::params![Uuid::from_u128(10).to_string(), 500, 2],
                |row| row.get(3))?;
            assert!(plan.contains("SEARCH") && plan.contains("INDEX"), "{plan}");
        }
        tx.rollback()?;
        Ok(())
    }).await.expect("seek in transaction");
    let rows = comments::seek(&db, None, Forward, two).await.unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0].number, count(1));

    // The equality scope and order come from a storage lookup, with id breaking ties.
    use posts::{ByAuthorIdStatusOrderByViews as Filter, ByAuthorIdStatusOrderByViewsKey as Anchor};
    let filter = Filter { author_id: id(1), status: BlogStatus::Live };
    assert_eq!(filter.seek(&db, None, Reverse, two).await.unwrap().len(), 1);
    db.call(move |connection| {
        let tx = connection.transaction()?;
        for n in 100..1100 {
            let mut row = post(n, &format!("Post {n}"));
            if n % 2 == 0 { row.status = BlogStatus::Draft; }
            if n > 800 { row.views = count(1); }
            posts::insert_in(&tx, &row)?;
        }
        let filter = Filter { author_id: id(1), status: BlogStatus::Live };
        let empty = Filter { author_id: id(2), status: BlogStatus::Live };
        let key = Anchor { views: count(2), id: id(501) };
        assert!(posts::delete_in(&tx, &key.id)?);
        assert!(empty.seek_in(&tx, Some(&key), Forward, two)?.is_empty());
        let first = filter.seek_in(&tx, None, Forward, two)?;
        assert_eq!(first[0].id, id(801));
        for (direction, expected) in [(Forward, [503, 505]), (Reverse, [499, 497])] {
            let rows = filter.seek_in(&tx, Some(&key), direction, two)?;
            assert_eq!(rows.into_iter().map(|row| row.id).collect::<Vec<_>>(), expected.map(id));
            let sql = Filter::seek_sql(direction, true);
            let mut query = tx.prepare(&format!("EXPLAIN QUERY PLAN {sql}"))?;
            let plans = query.query_map(
                fixture_storage::rusqlite::params![Uuid::from_u128(1).to_string(), "live", 2, Uuid::from_u128(501).to_string(), 2],
                |row| row.get::<_, String>(3),
            )?.collect::<fixture_storage::rusqlite::Result<Vec<_>>>()?;
            assert_eq!(plans.len(), 1, "{plans:?}");
            assert!(plans[0].contains("SEARCH") && plans[0].contains("ix_posts__lookup_"), "{plans:?}");
            println!("{direction:?} {plans:?}");
        }
        tx.rollback()?;
        Ok(())
    }).await.expect("filtered index traversal");
    // The worker reopens the same store. A revision change and the data
    // change commit together, including changes to the original anchor.
    use fixture_storage::entities::blog::revision as revisions;
    use fixture_types::models::{BlogWindow,BlogRevision};
    use fixture_client::{Client,DeclaredFailure,runtime::ClientConfig};
    async fn spawn_reader() -> Client {
        Client::spawn(env!("CARGO_BIN_EXE_fixture-sqlite-app"),&[],ClientConfig::default()).await.unwrap()
    }
    db.call(|conn|{
        let tx=conn.transaction()?;
        revisions::insert_in(&tx,&BlogRevision{author:id(1),version:id(110)})?;
        posts::insert_in(&tx,&post(21,"Second"))?;
        posts::insert_in(&tx,&post(22,"Third"))?;
        let mut hidden=post(23,"Private");
        hidden.status=BlogStatus::Draft;
        posts::insert_in(&tx,&hidden)?;
        tx.commit()?;
        Ok(())
    }).await.unwrap();
    let client=spawn_reader().await;
    let input=BlogWindow{author:id(1),after:None};
    let initial=fixture_sqlite_app::browse(&db,input.clone()).await.unwrap();
    assert_eq!(initial.ids,[id(10),id(21)]);
    let first=client.browse(input.clone()).await.unwrap();
    assert_eq!(initial.ids,first.ids);
    let next=BlogWindow{after:Some(first.next.unwrap()),..input.clone()};
    client.close().await;
    let client=spawn_reader().await;
    let tail=client.browse(next.clone()).await.unwrap();
    assert_eq!(tail.ids,[id(22)]);
    assert!(tail.next.is_none());
    db.call(|conn|{
        let tx=conn.transaction()?;
        assert!(posts::delete_in(&tx,&id(21))?);
        assert!(revisions::update_in(&tx,&BlogRevision{author:id(1),version:id(111)})?);
        tx.commit()?;
        Ok(())
    }).await.unwrap();
    let error=client.browse(next.clone()).await.err().unwrap();
    assert!(matches!(DeclaredFailure::from_rpc_error(&error),Some(DeclaredFailure::BlogStale)));
    assert!(fixture_sqlite_app::browse(&db,next).await.is_err());
    assert_eq!(client.browse(input).await.unwrap().ids,[id(10),id(22)]);
    client.close().await;
    for number in [22,23] {assert!(posts::delete(&db,id(number)).await.unwrap());}
    println!("Independent RPC delegation, direct lookup, filtering, restart, typed stale failure and restart from page one passed.");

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

async fn open() -> Database {
    Database::open_in_memory().await.expect("a database")
}

#[tokio::test]
async fn windows_of_one_scope_do_not_overlap() {
    let db = open().await;
    let insert = |row| bookings::insert(&db, row);
    let ten = "2026-01-01T10:00:00Z";
    let eleven = "2026-01-01T11:00:00Z";
    insert(booking(1, "a", ten, Some(eleven))).await.expect("first");
    // Half open: the next one may start where the last one ends.
    insert(booking(2, "a", eleven, Some("2026-01-01T12:00:00Z"))).await.expect("adjacent");
    insert(booking(3, "b", ten, Some(eleven))).await.expect("another scope");
    // Half a second inside the first window: compared as instants, not as text.
    let late = booking(4, "a", "2026-01-01T10:59:59.5Z", Some(eleven));
    assert!(insert(late.clone()).await.is_err());
    // The same window written with another offset.
    let offset = booking(4, "a", "2026-01-01T13:30:00+03:00", Some("2026-01-01T13:45:00+03:00"));
    assert!(insert(offset).await.is_err());
    // Rows outside `where` are free to overlap, until an update moves them into it.
    let mut draft = late;
    draft.status = BlogStatus::Draft;
    insert(draft.clone()).await.expect("a draft");
    draft.status = BlogStatus::Live;
    assert!(bookings::update(&db, draft).await.is_err());
    // A missing end stays open.
    insert(booking(5, "b", eleven, None)).await.expect("open ended");
    assert!(insert(booking(6, "b", "2027-01-01T00:00:00Z", None)).await.is_err());
    // A row does not overlap itself.
    let own = booking(1, "a", ten, Some("2026-01-01T10:30:00Z"));
    assert!(bookings::update(&db, own).await.expect("shrink"));
}

#[tokio::test]
async fn parents_never_form_a_cycle() {
    let db = open().await;
    categories::insert(&db, category(1, None)).await.expect("root");
    categories::insert(&db, category(2, Some(1))).await.expect("child");
    categories::insert(&db, category(3, Some(2))).await.expect("grandchild");
    assert!(categories::update(&db, category(1, Some(3))).await.is_err());
    assert!(categories::update(&db, category(1, Some(1))).await.is_err());
    assert!(categories::insert(&db, category(4, Some(4))).await.is_err());
    assert!(categories::update(&db, category(3, Some(1))).await.expect("move"));
}
