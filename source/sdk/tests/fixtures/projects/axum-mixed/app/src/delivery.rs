//! The independent simulator commits receipts separately from application state.
//! A receipt is authoritative. Without one, automatic retries remain fenced.
use sea_orm::{
    sea_query::Expr, ActiveValue::Set, ColumnTrait, ConnectionTrait, Database, DatabaseConnection,
    EntityTrait, QueryFilter, TransactionTrait,
};
use shelf_client::{models::ShelfLabel, shelf::catalog::library::issue_delivery, Client};
use shelf_entities::{shelf::delivery as offer, shelf::dispatch as receipt};

async fn move_state(db: &impl ConnectionTrait, code: &str, from: &str, to: &str) -> bool {
    offer::Entity::update_many()
        .col_expr(offer::Column::State, Expr::value(to.to_owned()))
        .filter(offer::Column::Code.eq(code))
        .filter(offer::Column::State.eq(from))
        .exec(db)
        .await
        .unwrap()
        .rows_affected
        == 1
}

async fn status(db: &DatabaseConnection, code: &str) -> String {
    offer::Entity::find_by_id(code.to_owned())
        .one(db)
        .await
        .unwrap()
        .unwrap()
        .state
}

async fn recover(db: &DatabaseConnection, code: &str) -> bool {
    let state = match receipt::Entity::find_by_id(code.to_owned())
        .one(db)
        .await
        .unwrap()
    {
        Some(r) if r.confirmed => "delivered",
        Some(_) => "failed",
        None => return false,
    };
    move_state(db, code, "uncertain", state).await
}

async fn usable(db: &DatabaseConnection, code: &str, now: i64) -> bool {
    offer::Entity::find_by_id(code.to_owned())
        .filter(offer::Column::State.eq("delivered"))
        .filter(offer::Column::Expires.gt(now))
        .one(db)
        .await
        .unwrap()
        .is_some()
}

// Run the simulator and reconciliation in independent processes. A dispatch
// exits abruptly after the durable write, before acknowledging its result.
const LOST_ACK: i32 = 86;
const FENCED: i32 = 87;

pub async fn worker(db: &DatabaseConnection, mode: &str, code: &str) {
    if mode == "recover" {
        if !recover(db, code).await {
            std::process::exit(FENCED);
        }
        return;
    }
    assert_eq!(mode, "dispatch");
    if !move_state(db, code, "pending", "uncertain").await {
        std::process::exit(FENCED);
    }
    if code != "unknown" {
        receipt::Entity::insert(receipt::ActiveModel {
            code: Set(code.into()),
            confirmed: Set(code != "failure"),
        })
        .exec(db)
        .await
        .unwrap();
    }
    std::process::exit(LOST_ACK);
}

fn race(mode: &str, code: &str) -> [i32; 2] {
    let mut workers = [(); 2].map(|_| {
        std::process::Command::new(std::env::current_exe().unwrap())
            .args([mode, code])
            .env("TOKIO_WORKER_THREADS", "2")
            .spawn()
            .unwrap()
    });
    let mut exits = workers
        .each_mut()
        .map(|child| child.wait().unwrap().code().unwrap());
    exits.sort();
    exits
}

async fn rejected(client: &Client, code: &str) {
    let error = shelf_client::shelf::catalog::library::redeem(client, ShelfLabel { code: code.into() })
        .await
        .unwrap_err();
    assert_eq!(error.status.unwrap().as_u16(), 409);
}

pub async fn verify(db: &DatabaseConnection, client: &Client) {
    let provider = Database::connect(std::env::var("DATABASE_URL").unwrap())
        .await
        .unwrap();
    for code in ["forbidden", "refuse", "broken"] {
        rejected(client, code).await;
        assert!(!move_state(db, code, "pending", "uncertain").await);
    }
    // A rolled-back claim must not result in a provider call.
    let tx = db.begin().await.unwrap();
    assert!(move_state(&tx, "new", "pending", "uncertain").await);
    assert_eq!(status(&provider, "new").await, "pending");
    tx.rollback().await.unwrap();
    assert!(receipt::Entity::find()
        .all(&provider)
        .await
        .unwrap()
        .is_empty());
    // Both claims read the same snapshot. PostgreSQL must abort one at commit.
    use sea_orm::IsolationLevel::Serializable;
    issue_delivery(
        client,
        ShelfLabel {
            code: "contender".into(),
        },
    )
    .await
    .unwrap();
    let winner = db
        .begin_with_config(Some(Serializable), None)
        .await
        .unwrap();
    let loser = provider
        .begin_with_config(Some(Serializable), None)
        .await
        .unwrap();
    for reader in [&winner, &loser] {
        for key in ["new", "contender"] {
            assert_eq!(
                offer::Entity::find_by_id(key.to_owned())
                    .one(reader)
                    .await
                    .unwrap()
                    .unwrap()
                    .state,
                "pending"
            );
        }
    }
    assert!(move_state(&winner, "new", "pending", "uncertain").await);
    assert!(move_state(&loser, "contender", "pending", "uncertain").await);
    winner.commit().await.unwrap();
    let failure = loser.commit().await.unwrap_err();
    assert!(failure.to_string().contains("serialize"), "{failure}");
    assert_eq!(status(db, "contender").await, "pending");
    assert!(receipt::Entity::find()
        .all(&provider)
        .await
        .unwrap()
        .is_empty());
    println!(
        "Serialization failure at commit left the losing intent pending with zero dispatches."
    );
    for (code, outcome) in [
        ("success", Some(true)),
        ("expired", Some(true)),
        ("failure", Some(false)),
        ("unknown", None),
    ] {
        let result = issue_delivery(client, ShelfLabel { code: code.into() })
            .await
            .unwrap();
        assert!(!usable(db, code, 0).await);
        rejected(client, code).await;
        assert_eq!(race("dispatch", code), [LOST_ACK, FENCED]);
        rejected(client, code).await;
        assert_eq!(status(db, code).await, "uncertain");
        let observed = receipt::Entity::find_by_id(code.to_owned())
            .one(&provider)
            .await
            .unwrap()
            .map(|row| row.confirmed);
        assert_eq!(observed, outcome);
        let recovered = if outcome.is_some() { 0 } else { FENCED };
        assert_eq!(race("recover", code), [recovered, FENCED]);
        assert_eq!(race("dispatch", code), [FENCED, FENCED]);
        println!("After process loss: {code}, receipt {observed:?}, recovery exit {recovered}, both retries fenced.");
        assert_eq!(
            usable(db, code, result.expires - 1).await,
            outcome == Some(true)
        );
        assert!(!usable(db, code, result.expires).await);
        assert_eq!(
            status(db, code).await,
            match outcome {
                Some(true) => "delivered",
                Some(false) => "failed",
                None => "uncertain",
            }
        );
        if code == "expired" {
            offer::Entity::update_many()
                .col_expr(offer::Column::Expires, Expr::value(0_i64))
                .filter(offer::Column::Code.eq(code))
                .exec(db)
                .await
                .unwrap();
        }
        if code == "success" {
            let request =
                || shelf_client::shelf::catalog::library::redeem(client, ShelfLabel { code: code.into() });
            let (a, b) = tokio::join!(request(), request());
            assert_ne!(a.is_ok(), b.is_ok());
            assert_eq!(a.or(b).unwrap().code, code);
            assert_eq!(status(db, code).await, "redeemed");
        }
        rejected(client, code).await;
        println!("Generated client redemption checked after recovery for {code}.");
    }
    assert_eq!(
        receipt::Entity::find().all(&provider).await.unwrap().len(),
        3
    );
    println!("Pending claim, lost acknowledgement, fenced recovery, expiry, refusal and parked uncertainty passed.");
}
