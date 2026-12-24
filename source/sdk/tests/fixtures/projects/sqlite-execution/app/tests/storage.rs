use fixture_client::Client;
use fixture_storage::{entities::notes::note as notes_note, Database};
use fixture_types::models::{NotesNote, NotesText, NotesVersion};

fn note(id: &str, title: &str, version: i64) -> NotesNote {
    NotesNote {
        id: NotesText::new(id.into()).unwrap(),
        title: NotesText::new(title.into()).unwrap(),
        version: NotesVersion::new(version),
    }
}

#[tokio::test]
async fn direct_and_rpc_observe_the_same_guarded_update() {
    let file = std::env::var("FIXTURE_DB").unwrap();
    let db = Database::open(&file).await.unwrap();
    for id in ["c", "a", "b"] {
        fixture_storage::operations::notes_ensure(&db, note(id, id, 1))
            .await
            .unwrap();
    }
    for name in ["z", "w"] {
        fixture_storage::entities::notes::tag::insert(
            &db,
            fixture_types::models::NotesTag {
                id: NotesText::new(name.into()).unwrap(),
                parent: NotesText::new("a".into()).unwrap(),
            },
        )
        .await
        .unwrap();
    }
    let before = fixture_storage::operations::notes_list(&db).await.unwrap();
    assert_eq!(
        before.iter().map(|row| row.title.get()).collect::<Vec<_>>(),
        ["a", "b"]
    );
    assert_eq!(*before[0].count.get(), 2);
    assert_eq!(
        before[0]
            .tags
            .iter()
            .map(|tag| tag.key.get())
            .collect::<Vec<_>>(),
        ["w", "z"]
    );
    assert_eq!(*before[1].count.get(), 0);
    assert!(before[1].tags.is_empty());
    let client = Client::spawn(env!("CARGO_BIN_EXE_local-notes"), &[], Default::default())
        .await
        .unwrap();
    assert_eq!(client.list().await.unwrap(), before);
    let key = |id: &str| fixture_types::models::NotesKey {
        id: NotesText::new(id.into()).unwrap(),
    };
    client.ensure(note("a", "ignored", 2)).await.unwrap();
    assert_eq!(client.find(key("a")).await.unwrap().title.get(), "a");
    let absent = client.find(key("absent")).await.unwrap_err();
    assert_eq!(absent.failure_code(), Some("absent"));
    client.replace(note("b", "new", 2)).await.unwrap();
    assert_eq!(client.find(key("b")).await.unwrap().title.get(), "new");
    let (local, remote) = tokio::join!(
        fixture_storage::operations::notes_rename(&db, note("a", "local", 1)),
        client.rename(note("a", "remote", 1))
    );
    assert_ne!(local.is_ok(), remote.is_ok());
    let winner = if local.is_ok() { "local" } else { "remote" };
    let conflict = client.rename(note("a", "stale", 1)).await.unwrap_err();
    assert_eq!(conflict.failure_code(), Some("changed"));
    assert_eq!(client.list().await.unwrap()[0].title.get(), winner);
    let browse = |limit, after| fixture_types::models::NotesBrowse {
        limit: NotesVersion::new(limit),
        after,
    };
    let first = client.browse(browse(1, None)).await.unwrap();
    assert_eq!(first.items[0].key.get(), "a");
    let token = first.next.unwrap();
    assert!(client.browse(browse(6, None)).await.is_err());
    assert!(client
        .browse(browse(1, Some(NotesText::new("fake".into()).unwrap())))
        .await
        .is_err());
    let direct = fixture_storage::operations::notes_browse(&db, "reader".into(), browse(1, None))
        .await
        .unwrap();
    assert!(fixture_storage::operations::notes_browse(
        &db,
        "other".into(),
        browse(2, direct.next.clone())
    )
    .await
    .is_err());
    assert!(fixture_storage::operations::notes_browse(
        &db,
        "reader".into(),
        browse(2, Some(token.clone()))
    )
    .await
    .is_err());
    let last = client.browse(browse(2, Some(token))).await.unwrap();
    assert_eq!(
        last.items.iter().map(|r| r.key.get()).collect::<Vec<_>>(),
        ["b", "c"]
    );
    assert_eq!(last.next, None);
    let visible = client.visible(browse(4, None)).await.unwrap();
    assert_eq!(
        visible
            .items
            .iter()
            .map(|r| r.key.get())
            .collect::<Vec<_>>(),
        ["a", "b"]
    );
    let page = client.visible(browse(1, None)).await.unwrap();
    assert!(client.browse(browse(1, page.next)).await.is_err());
    let edition = NotesVersion::new;
    let first = fixture_storage::operations::notes_visible(
        &db,
        edition(2),
        "reader".into(),
        browse(1, None),
    )
    .await
    .unwrap();
    assert!(first.next.is_some());
    assert!(fixture_storage::operations::notes_visible(
        &db,
        edition(1),
        "reader".into(),
        browse(1, first.next)
    )
    .await
    .is_err());
    use fixture_storage::entities::notes::draft;
    use fixture_types::models::{NotesChanges, NotesDraft};
    let draft_id = NotesText::new("draft".into()).unwrap();
    draft::insert(
        &db,
        NotesDraft {
            id: draft_id.clone(),
            title: Some(draft_id.clone()),
            removed: None,
        },
    )
    .await
    .unwrap();
    let amend = |title| NotesChanges {
        id: draft_id.clone(),
        title,
    };
    client.amend(amend(None)).await.unwrap();
    assert_eq!(
        draft::get(&db, draft_id.clone())
            .await
            .unwrap()
            .unwrap()
            .title,
        Some(draft_id.clone())
    );
    client.amend(amend(Some(None))).await.unwrap();
    assert_eq!(
        draft::get(&db, draft_id.clone())
            .await
            .unwrap()
            .unwrap()
            .title,
        None
    );
    client.archive(key("draft")).await.unwrap();
    assert_eq!(
        client
            .archive(key("draft"))
            .await
            .unwrap_err()
            .failure_code(),
        Some("absent")
    );
    assert_eq!(
        client
            .amend(amend(Some(Some(draft_id.clone()))))
            .await
            .unwrap_err()
            .failure_code(),
        Some("absent")
    );
    let stored = draft::get(&db, draft_id).await.unwrap().unwrap();
    assert!(stored.removed.is_some());
    assert_eq!(stored.title, None);
    use std::sync::{
        atomic::{AtomicUsize, Ordering},
        Arc,
    };
    let observed = Arc::new(AtomicUsize::new(0));
    let events = observed.clone();
    let _subscription = client.on_removed(move |_| {
        events.fetch_add(1, Ordering::SeqCst);
    });
    let keys = |ids: &[&str]| fixture_types::models::NotesKeys {
        ids: ids
            .iter()
            .map(|name| NotesText::new(name.to_string()).unwrap())
            .collect(),
    };
    let stored_version = |id: &str| notes_note::get(&db, NotesText::new(id.to_string()).unwrap());
    assert!(client.advance(keys(&["b", "missing"])).await.is_err());
    assert_eq!(
        *stored_version("b").await.unwrap().unwrap().version.get(),
        2
    );
    client.advance(keys(&["c", "b"])).await.unwrap();
    assert_eq!(
        *stored_version("b").await.unwrap().unwrap().version.get(),
        3
    );
    assert_eq!(
        *stored_version("c").await.unwrap().unwrap().version.get(),
        2
    );
    assert!(client.remove(keys(&["b", "b"])).await.is_err());
    assert_eq!(
        client
            .remove(keys(&["b", "missing"]))
            .await
            .unwrap_err()
            .failure_code(),
        Some("absent")
    );
    assert!(client.find(key("b")).await.is_ok());
    assert_eq!(observed.load(Ordering::SeqCst), 0);
    client.remove(keys(&["c", "b"])).await.unwrap();
    for name in ["b", "c"] {
        assert!(notes_note::get(&db, NotesText::new(name.into()).unwrap())
            .await
            .unwrap()
            .is_none());
    }
    assert_eq!(observed.load(Ordering::SeqCst), 1);
    let mut published = 0;
    let excessive = keys(&["x", "y", "z", "w"]);
    assert!(matches!(
        fixture_storage::operations::notes_remove(&db, || published += 1, excessive).await,
        Err(fixture_storage::Error::InvalidBatch)
    ));
    assert!(fixture_storage::operations::notes_remove(
        &db,
        || published += 1,
        keys(&["a", "missing"])
    )
    .await
    .is_err());
    assert_eq!(published, 0);
    client.close().await;
    drop(db);
    let reopened = Database::open(&file).await.unwrap();
    let key = NotesText::new("a".into()).unwrap();
    assert_eq!(
        notes_note::get(&reopened, key).await.unwrap(),
        Some(note("a", winner, 2))
    );
}
