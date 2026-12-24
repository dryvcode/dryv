//! Publish two independent sources to a common searchable projection.
//! Only this writer runs while the revision-bound service is active.
use crate::{get, ids, Access, Rank, CLOCK};
use sea_orm::{
    ActiveModelTrait, ActiveValue::Set, DatabaseConnection, DatabaseTransaction, EntityTrait,
    TransactionTrait,
};
use search_api::{
    persistence::{DatabaseService, PageRevision},
    routers::build_catalog_discovery_router,
    ApiError,
};
use search_entities::{
    catalog::guide as guide, catalog::item as item, catalog::membership as membership,
    catalog::package as package, catalog::revision as revision,
};
use std::sync::{
    atomic::{AtomicBool, AtomicUsize, Ordering::SeqCst},
    Arc,
};

pub static QUERIES: AtomicUsize = AtomicUsize::new(0);
static FIXED: AtomicBool = AtomicBool::new(false);
pub fn clock() -> String {
    if FIXED.load(SeqCst) {
        CLOCK.load(SeqCst)
    } else {
        CLOCK.fetch_add(1, SeqCst)
    }
    .to_string()
}

struct Revision;
#[async_trait::async_trait]
impl PageRevision for Revision {
    async fn revision(&self, tx: &DatabaseTransaction, _: &str) -> Result<u64, ApiError> {
        let row = revision::Entity::find_by_id(1)
            .one(tx)
            .await
            .map_err(|_| ApiError::internal())?
            .ok_or_else(ApiError::internal)?;
        row.version.try_into().map_err(|_| ApiError::internal())
    }
}

async fn publish(tx: &DatabaseTransaction, id: i32, title: String, source: &str, released: bool) {
    let grant = membership::Entity::find_by_id(id)
        .one(tx)
        .await
        .unwrap()
        .unwrap();
    item::Entity::insert(item::ActiveModel {
        id: Set(id),
        display_name: Set(title),
        tenant: Set("east".into()),
        state: Set(if released { "published" } else { "draft" }.into()),
        visible: Set(grant.allowed),
        body_text: Set(None),
        kind: Set(source.into()),
        namespace: Set(Some(
            if grant.allowed && released {
                source
            } else {
                "hidden"
            }
            .into(),
        )),
        popular: Set(1),
        created_at: Set(id),
        updated_at: Set(id),
        stars: Set(1),
        downloads: Set(1),
        ..Default::default()
    })
    .exec(tx)
    .await
    .unwrap();
}

async fn advance(tx: &DatabaseTransaction) {
    use sea_orm::{sea_query::LockType, QuerySelect};
    let current = revision::Entity::find_by_id(1)
        .lock(LockType::Update)
        .one(tx)
        .await
        .unwrap()
        .unwrap();
    revision::ActiveModel {
        id: Set(1),
        version: Set(current.version + 1),
        ..Default::default()
    }
    .update(tx)
    .await
    .unwrap();
}

pub async fn exercise(db: DatabaseConnection) {
    let tx = db.begin().await.unwrap();
    revision::Entity::insert(revision::ActiveModel {
        id: Set(1),
        version: Set(0),
        ..Default::default()
    })
    .exec(&tx)
    .await
    .unwrap();
    for id in 30001..=30006 {
        membership::Entity::insert(membership::ActiveModel {
            id: Set(id),
            allowed: Set(id != 30005),
            ..Default::default()
        })
        .exec(&tx)
        .await
        .unwrap();
        if id % 2 == 1 {
            guide::Entity::insert(guide::ActiveModel {
                id: Set(id),
                title: Set(format!("orchard {id}")),
                published: Set(true),
                ..Default::default()
            })
            .exec(&tx)
            .await
            .unwrap();
        } else {
            package::Entity::insert(package::ActiveModel {
                id: Set(id),
                title: Set(format!("orchard {id}")),
                released: Set(id != 30006),
                ..Default::default()
            })
            .exec(&tx)
            .await
            .unwrap();
        }
    }
    for row in guide::Entity::find().all(&tx).await.unwrap() {
        publish(&tx, row.id, row.title, "manual", row.published).await;
    }
    for row in package::Entity::find().all(&tx).await.unwrap() {
        publish(&tx, row.id, row.title, "package", row.released).await;
    }
    advance(&tx).await;
    tx.commit().await.unwrap();
    let service = Arc::new(
        DatabaseService::new(db.clone(), Access)
            .with_page_revision(Arc::new(Revision))
            .with_search_ranking(Arc::new(Rank)),
    );
    let app = build_catalog_discovery_router(service, Arc::new(Access));
    let query = "q=orchard&sort=relevance&limit=2";
    FIXED.store(true, SeqCst);
    QUERIES.store(0, SeqCst);
    let first = get(&app, "a", query).await.unwrap();
    let cold = QUERIES.swap(0, SeqCst);
    let hit = get(&app, "a", query).await.unwrap();
    let warm = QUERIES.load(SeqCst);
    assert!(
        cold > warm && warm > 0,
        "cache lookup {warm}, first traversal {cold}"
    );
    assert_eq!(first.after, hit.after);
    let resume = format!("{query}&after={}", first.after.as_ref().unwrap());
    CLOCK.fetch_add(1, SeqCst);
    let second = get(&app, "a", &resume).await.unwrap();
    assert!(second.after.is_none());
    assert_eq!(
        [ids(&first), ids(&second)].concat(),
        [30001, 30002, 30003, 30004]
    );
    for page in [&first, &second] {
        assert_eq!(page.total, 4);
        for facets in [&page.counts.spaces, &page.counts.kinds] {
            assert_eq!(
                facets
                    .iter()
                    .map(|b| (b.value.as_str(), b.count))
                    .collect::<Vec<_>>(),
                [("manual", 2), ("package", 2)]
            );
        }
        for hit in &page.items {
            assert_eq!(hit.display_name, format!("orchard {}", hit.id));
        }
    }
    for id in [30002, 30003, 30004] {
        let tx = db.begin().await.unwrap();
        match id {
            30002 => {
                membership::ActiveModel {
                    id: Set(id),
                    allowed: Set(false),
                    ..Default::default()
                }
                .update(&tx)
                .await
                .unwrap();
                item::ActiveModel {
                    id: Set(id),
                    visible: Set(false),
                    ..Default::default()
                }
                .update(&tx)
                .await
                .unwrap();
            }
            30003 => {
                item::ActiveModel {
                    id: Set(id),
                    body_text: Set(Some("orchard orchard".into())),
                    ..Default::default()
                }
                .update(&tx)
                .await
                .unwrap();
            }
            _ => {
                item::Entity::delete_by_id(id).exec(&tx).await.unwrap();
            }
        }
        let before = get(&app, "a", query).await.unwrap();
        let continuation = format!("{query}&after={}", before.after.as_ref().unwrap());
        advance(&tx).await;
        tx.commit().await.unwrap();
        assert_eq!(
            get(&app, "a", &continuation).await.unwrap_err(),
            axum::http::StatusCode::UNPROCESSABLE_ENTITY
        );
        let refreshed = get(&app, "a", query).await.unwrap();
        assert_eq!(refreshed.total, if id == 30004 { 2 } else { 3 });
        assert!(!ids(&refreshed).contains(&30002));
        if id == 30003 {
            assert_eq!(ids(&refreshed)[0], 30003);
        }
    }
    println!("Two sources, exclusions, related grant, moved rank and deletion invalidated stale pages. Statements cold={cold}, cached={warm}.");
}
