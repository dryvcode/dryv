//! A query available to both background work and the service adapter.
mod repository;
mod services;
use sea_orm::{ColumnTrait, ConnectionTrait, DbErr, EntityTrait, QueryFilter, QuerySelect};
use shelf_entities::results::ShelfRanked;
use shelf_entities::shelf::book::{Column, Entity};

use shelf_api::{
    models::ShelfReport,
    persistence::{DatabaseService, PolicyEvaluator},
    routers::ShelfLibraryServiceExtensions,
    ApiError,
};

/// Run the same policy-checked read from a background task.
pub async fn report<P: PolicyEvaluator, X: ShelfLibraryServiceExtensions>(
    service: &DatabaseService<P, X>,
) -> Result<Vec<ShelfReport>, ApiError> {
    services::stats::Stats::execute(repository::stats::Stats(service)).await
}

pub async fn tickets<P: PolicyEvaluator, X: ShelfLibraryServiceExtensions>(
    service: &DatabaseService<P, X>,
) -> Result<Vec<shelf_api::models::ShelfTicketView>, ApiError> {
    services::tickets::Tickets::execute(repository::tickets::Tickets(service)).await
}

pub async fn lookup(db: &impl ConnectionTrait, code: &str) -> Result<Vec<String>, DbErr> {
    Entity::find()
        .select_only()
        .column_as(Column::Code, shelf_entities::results::ShelfResult::CODE)
        .filter(Column::Code.eq(code))
        .limit(1)
        .into_model::<shelf_entities::results::ShelfResult>()
        .all(db)
        .await
        .map(|rows| rows.into_iter().map(|row| row.code).collect())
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
    use sea_orm::Iterable;
    use shelf_entities::shelf::{rating as shelf_rating, title as shelf_title};
    Ok(shelf_rating::Entity::find_by_id(rating.to_owned())
        .inner_join(shelf_title::Entity)
        .select_only()
        .columns(shelf_title::Column::iter())
        .into_model::<shelf_title::Model>()
        .one(db)
        .await?
        .map(|row| row.branch))
}

/// A bounded projection over a compound reference followed by an optional one.
pub async fn ranked(
    db: &impl ConnectionTrait,
    title_code: &str,
    limit: std::num::NonZeroU32,
) -> Result<Vec<ShelfRanked>, DbErr> {
    use sea_orm::{sea_query::NullOrdering, JoinType, Order, QueryOrder, Related};
    use shelf_entities::{shelf::book as book, shelf::rating as rating, shelf::title as title};

    use sea_orm::sea_query::{Alias, Expr};
    let alternate = Alias::new(ShelfRanked::FALLBACK);
    rating::Entity::find()
        .select_only()
        .column_as(rating::Column::Id, ShelfRanked::RATING)
        .column_as(title::Column::Branch, ShelfRanked::BRANCH)
        .column_as(book::Column::Code, ShelfRanked::LABEL)
        .column_as(
            Expr::col((alternate.clone(), book::Column::Code)),
            ShelfRanked::FALLBACK,
        )
        .join_as(
            JoinType::LeftJoin,
            <rating::Entity as Related<book::Entity>>::to(),
            alternate,
        )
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
        .into_model::<ShelfRanked>()
        .all(db)
        .await
}
