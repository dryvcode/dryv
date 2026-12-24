//! Build the same inputs through generated entities on fresh and evolved releases.
use sea_orm::{ActiveValue::Set, DatabaseConnection, EntityTrait};
use shelf_entities::{shelf::book as book, shelf::rating as rating, shelf::title as title};

fn rating(id: &str, branch: &str, score: Option<f64>, published: bool) -> rating::ActiveModel {
    rating::ActiveModel {
        id: Set(id.into()),
        title: Set("same".into()),
        branch: Set(branch.into()),
        alternate: Set((id == "5" || id == "2").then(|| "alternate".into())),
        score: Set(score),
        published: Set(published),
        ..Default::default()
    }
}

pub async fn catalog(db: &DatabaseConnection) {
    for (code, notes) in [
        ("a", "private"),
        ("catalog", "not projected"),
        ("alternate", "second reference"),
    ] {
        book::Entity::insert(book::ActiveModel {
            code: Set(code.into()),
            notes: Set(notes.into()),
            ..Default::default()
        })
        .exec(db)
        .await
        .unwrap();
    }
    for branch in ["east", "north", "south", "west"] {
        title::Entity::insert(title::ActiveModel {
            code: Set("same".into()),
            branch: Set(branch.into()),
            book: Set((branch == "east").then(|| "catalog".into())),
            ..Default::default()
        })
        .exec(db)
        .await
        .unwrap();
    }
    rating::Entity::insert_many([
        rating("1", "east", Some(2.), true),
        rating("2", "east", Some(5.), true),
        rating("3", "east", Some(97.), false),
        rating("4", "north", None, true),
        rating("5", "west", Some(8.), true),
        rating("6", "south", Some(9.), false),
    ])
    .exec(db)
    .await
    .unwrap();
    assert!(
        rating::Entity::insert(rating("bad", "missing", Some(10.), true))
            .exec(db)
            .await
            .is_err()
    );
}

pub async fn volume(db: &DatabaseConnection) {
    for start in (0..10_000).step_by(500) {
        rating::Entity::insert_many(
            (start..start + 500).map(|id| rating(&format!("extra{id}"), "east", Some(1.), true)),
        )
        .exec(db)
        .await
        .unwrap();
    }
}
