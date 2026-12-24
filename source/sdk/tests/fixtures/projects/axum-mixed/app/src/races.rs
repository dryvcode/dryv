//! Transaction tests over generated entities and the installed partial index.
use sea_orm::{
    sea_query::Expr, ActiveValue::Set, ColumnTrait, DatabaseConnection, DatabaseTransaction,
    EntityTrait, PaginatorTrait, QueryFilter, QueryOrder, QuerySelect, SqlErr, TransactionTrait,
};
use shelf_entities::{
    shelf::acceptance as acceptance, shelf::custodian as custodian, shelf::offer as offer,
};
use tokio::sync::Barrier;

async fn leave(db: &DatabaseConnection, ready: &Barrier, actor: &str) -> bool {
    let tx = db.begin().await.unwrap();
    ready.wait().await;
    // Lock the complete scoped set in a consistent order before testing its size.
    let owners = custodian::Entity::find()
        .filter(custodian::Column::Collection.eq("rare"))
        .order_by_asc(custodian::Column::Actor)
        .lock_exclusive()
        .all(&tx)
        .await
        .unwrap();
    if owners.len() <= 1 || !owners.iter().any(|row| row.actor == actor) {
        tx.rollback().await.unwrap();
        return false;
    }
    let result = custodian::Entity::delete_by_id(("rare".to_owned(), actor.to_owned()))
        .exec(&tx)
        .await
        .unwrap();
    assert_eq!(result.rows_affected, 1);
    tx.commit().await.unwrap();
    true
}

fn draft(id: &str, deadline: i64) -> offer::ActiveModel {
    offer::ActiveModel {
        id: Set(id.into()),
        collection: Set("rare".into()),
        recipient: Set("reader".into()),
        deadline: Set(deadline),
        pending: Set(true),
    }
}

async fn propose(db: &DatabaseConnection, ready: &Barrier, id: &str) -> bool {
    let tx = db.begin().await.unwrap();
    ready.wait().await;
    let row = draft(id, 20);
    match offer::Entity::insert(row).exec(&tx).await {
        Ok(_) => {
            tx.commit().await.unwrap();
            true
        }
        Err(error) => {
            assert!(
                matches!(error.sql_err(), Some(SqlErr::UniqueConstraintViolation(_))),
                "{error}"
            );
            tx.rollback().await.unwrap();
            false
        }
    }
}

async fn accept(tx: &DatabaseTransaction, id: &str, actor: &str, now: i64) -> bool {
    let result = offer::Entity::update_many()
        .col_expr(offer::Column::Pending, Expr::value(false))
        .filter(offer::Column::Id.eq(id))
        .filter(offer::Column::Recipient.eq(actor))
        .filter(offer::Column::Pending.eq(true))
        .filter(offer::Column::Deadline.gt(now))
        .exec(tx)
        .await
        .unwrap();
    if result.rows_affected == 0 {
        return false;
    }
    acceptance::Entity::insert(acceptance::ActiveModel {
        offer: Set(id.into()),
        actor: Set(actor.into()),
    })
    .exec(tx)
    .await
    .unwrap();
    true
}

pub async fn verify(db: &DatabaseConnection) {
    for (collection, actor) in [("rare", "a"), ("rare", "b"), ("other", "c")] {
        custodian::Entity::insert(custodian::ActiveModel {
            collection: Set(collection.into()),
            actor: Set(actor.into()),
        })
        .exec(db)
        .await
        .unwrap();
    }
    let ready = Barrier::new(2);
    let (a, b) = tokio::join!(leave(db, &ready, "a"), leave(db, &ready, "b"));
    assert_ne!(a, b);
    assert_eq!(
        custodian::Entity::find()
            .filter(custodian::Column::Collection.eq("rare"))
            .count(db)
            .await
            .unwrap(),
        1
    );
    let (a, b) = tokio::join!(propose(db, &ready, "one"), propose(db, &ready, "two"));
    assert_ne!(a, b);
    let winner = if a { "one" } else { "two" };
    let tx = db.begin().await.unwrap();
    // A retry with another ID must address the partial index and return the winning row.
    let extended = offer::Entity::insert(draft("retry", 30))
        .on_conflict(
            offer::conflict_on_collection_where_pending_is_true()
                .update_column(offer::Column::Deadline)
                .to_owned(),
        )
        .exec_with_returning(&tx)
        .await
        .unwrap();
    assert_eq!(extended.id, winner);
    assert_eq!(extended.deadline, 30);
    tx.rollback().await.unwrap();
    println!("Generated partial conflict target returned the original offer and rolled back.");
    let tx = db.begin().await.unwrap();
    assert!(!accept(&tx, winner, "stranger", 19).await);
    assert!(!accept(&tx, winner, "reader", 20).await);
    assert!(!accept(&tx, winner, "reader", 21).await);
    assert!(accept(&tx, winner, "reader", 19).await);
    assert_eq!(acceptance::Entity::find().count(&tx).await.unwrap(), 1);
    assert_eq!(acceptance::Entity::find().count(db).await.unwrap(), 0);
    tx.rollback().await.unwrap();
    assert_eq!(acceptance::Entity::find().count(db).await.unwrap(), 0);
    assert!(!propose(db, &Barrier::new(1), "still-occupied").await);
    let attempt = || async {
        let tx = db.begin().await.unwrap();
        ready.wait().await;
        let result = accept(&tx, winner, "reader", 19).await;
        tx.commit().await.unwrap();
        result
    };
    let (a, b) = tokio::join!(attempt(), attempt());
    assert_ne!(a, b);
    let accepted = acceptance::Entity::find().all(db).await.unwrap();
    assert_eq!(accepted.len(), 1);
    assert_eq!(accepted[0].offer, winner);
    assert_eq!(accepted[0].actor, "reader");
    assert!(propose(db, &Barrier::new(1), "replacement").await);
    println!(
        "Last custodian, competing offers, expiry boundary, rollback and single acceptance passed."
    );
}
