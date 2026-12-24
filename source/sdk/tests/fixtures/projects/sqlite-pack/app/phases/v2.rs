//! Changed contract: the same file is upgraded in place and keeps its rows.

use fixture_storage::entities::{blog::author as authors, blog::comment as comments, blog::post as posts};
use fixture_storage::rusqlite::Connection;
use fixture_storage::{Database, Error};
use fixture_types::models::{BlogCount, BlogId, BlogName, BlogStatus};
use fixture_types::uuid::Uuid;

fn id(number: u128) -> BlogId {
    BlogId::new(Uuid::from_u128(number))
}

/// Empty when the table does not exist.
fn columns(path: &str, table: &str) -> Vec<String> {
    let connection = Connection::open(path).expect("open");
    let mut statement = connection
        .prepare("SELECT name FROM pragma_table_info(?)")
        .expect("prepare");
    let names = statement.query_map([table], |row| row.get(0)).expect("query");
    names.collect::<Result<_, _>>().expect("names")
}

#[tokio::test]
async fn upgrades_and_keeps_the_data() {
    let path = std::env::var("FIXTURE_DB").expect("FIXTURE_DB");
    // A required column without a default is refused until a backfill fills it, and a refused
    // upgrade leaves the old names in place.
    assert!(matches!(Database::open(&path).await, Err(Error::Migration(_))));
    assert!(matches!(
        Database::open_with(&path, |_| Ok(())).await,
        Err(Error::Migration(_))
    ));
    let failing = Database::open_with(&path, |connection| {
        connection.execute("UPDATE writers SET handle = 'ada'", [])?;
        Err(Error::Migration("stop".into()))
    })
    .await;
    assert!(failing.is_err());
    assert!(columns(&path, "writers").is_empty());
    assert!(columns(&path, "posts").contains(&"title".to_owned()));

    let db = Database::open_with(&path, |connection| {
        connection.execute(
            "UPDATE writers SET handle = lower(name) WHERE handle IS NULL",
            [],
        )?;
        Ok(())
    })
    .await
    .expect("the database is upgraded");
    assert!(columns(&path, "authors").is_empty());
    let author = authors::get(&db, id(1)).await.expect("read").expect("moved");
    assert_eq!(author.handle, BlogName::new("ada".into()).expect("name"));
    let mut stored = posts::get(&db, id(10)).await.expect("read").expect("kept");
    assert_eq!(stored.headline, BlogName::new("Changed".into()).expect("name"));
    assert_eq!(stored.rating, BlogCount::new(3).expect("count"));
    assert_eq!(stored.subtitle, None);
    // The rebuild of posts did not cascade to or detach the comments.
    assert_eq!(comments::list(&db, 10, 0).await.expect("list").len(), 1);

    stored.status = BlogStatus::Archived;
    assert!(posts::update(&db, stored).await.expect("the new enum value is accepted"));

    // The foreign key followed the renamed table.
    let mut orphan = posts::get(&db, id(10)).await.expect("read").expect("kept");
    orphan.id = id(30);
    orphan.author_id = id(9);
    assert!(posts::insert(&db, orphan).await.is_err());

    // Opening again changes nothing and does not run the backfill.
    Database::open_with(&path, |_| Err(Error::Migration("ran".into())))
        .await
        .expect("reopen");

    // A rule whose trigger is new is checked against the rows that exist.
    db.call(|connection| {
        connection.execute_batch(
            "DROP TRIGGER tg_categories__tree_insert; DROP TRIGGER tg_categories__tree_update; \
             INSERT INTO categories (id, parent_id) VALUES ('x', 'x');",
        )?;
        Ok(())
    })
    .await
    .expect("drift");
    assert!(matches!(Database::open(&path).await, Err(Error::Migration(_))));
    db.call(|connection| {
        connection.execute("DELETE FROM categories WHERE id = 'x'", [])?;
        Ok(())
    })
    .await
    .expect("repair");
    Database::open(&path).await.expect("the triggers are created again");

    // A column the contract does not know would be lost by the next rebuild, so it is refused.
    db.call(|connection| {
        connection.execute_batch(
            "ALTER TABLE writers ADD COLUMN extra TEXT; \
             UPDATE _dryv_tables SET body = '' WHERE name = 'writers';",
        )?;
        Ok(())
    })
    .await
    .expect("drift");
    assert!(matches!(Database::open(&path).await, Err(Error::Migration(_))));
    let authors: i64 = db
        .call(|connection| {
            Ok(connection.query_row("SELECT count(*) FROM writers", [], |row| row.get(0))?)
        })
        .await
        .expect("count");
    assert_eq!(authors, 1);
}
