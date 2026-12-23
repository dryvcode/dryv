//! A query available to both background work and the service adapter.
use sea_orm::{ColumnTrait, ConnectionTrait, DbErr, EntityTrait, QueryFilter, QuerySelect};
use shelf_entities::shelf_book::{Column, Entity};

pub async fn lookup(db: &impl ConnectionTrait, code: &str) -> Result<Vec<String>, DbErr> {
    Entity::find()
        .select_only()
        .column(Column::Code)
        .filter(Column::Code.eq(code))
        .limit(1)
        .into_tuple::<String>()
        .all(db)
        .await
}

pub async fn remove(db: &impl ConnectionTrait, code: &str) -> Result<u64, DbErr> {
    Ok(Entity::delete_many()
        .filter(Column::Code.eq(code))
        .exec(db)
        .await?
        .rows_affected)
}

/// Resolve a title with the generated relation, including its branch.
pub async fn title_branch(
    db: &impl ConnectionTrait,
    rating: &str,
) -> Result<Option<String>, DbErr> {
    use shelf_entities::{shelf_rating, shelf_title};
    Ok(shelf_rating::Entity::find_by_id(rating.to_owned())
        .find_also_related(shelf_title::Entity)
        .one(db)
        .await?
        .and_then(|(_, title)| title.map(|row| row.branch)))
}

/// A bounded projection over a compound reference followed by an optional one.
pub async fn ranked(
    db: &impl ConnectionTrait,
    title_code: &str,
    limit: std::num::NonZeroU32,
) -> Result<Vec<(String, String, Option<String>)>, DbErr> {
    use sea_orm::{sea_query::NullOrdering, JoinType, Order, QueryOrder, Related};
    use shelf_entities::{shelf_book as book, shelf_rating as rating, shelf_title as title};

    rating::Entity::find()
        .select_only()
        .column(rating::Column::Id)
        .column(title::Column::Branch)
        .column(book::Column::Code)
        .inner_join(title::Entity)
        .join(
            JoinType::LeftJoin,
            <title::Entity as Related<book::Entity>>::to(),
        )
        .filter(title::Column::Code.eq(title_code))
        .filter(rating::Column::Published.eq(true))
        .order_by_with_nulls(rating::Column::Score, Order::Desc, NullOrdering::Last)
        .order_by_asc(rating::Column::Id)
        .limit(u64::from(limit.get()))
        .into_tuple::<(String, String, Option<String>)>()
        .all(db)
        .await
}
