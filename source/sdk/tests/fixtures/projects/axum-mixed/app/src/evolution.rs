//! Same typed checks run on upgraded and freshly installed databases.
use sea_orm::{
    ActiveValue::Set, ColumnTrait, DatabaseConnection, EntityTrait, QueryFilter, QuerySelect,
};
use shelf_entities::shelf::ticket::{stage_values, ActiveModel, Column, Entity};

pub async fn exercise(db: &DatabaseConnection, phase: &str) {
    if phase == "seed" || phase == "fresh" {
        Entity::insert(ActiveModel {
            id: Set("first".into()),
            stage: Set(stage_values::OPEN.into()),
            #[cfg(not(feature = "renamed"))]
            label: Set("preserved".into()),
            #[cfg(feature = "renamed")]
            caption: Set("preserved".into()),
            ..Default::default()
        })
        .exec(db)
        .await
        .unwrap();
    }
    #[cfg(feature = "transition")]
    {
        let changed = Entity::update_many()
            .col_expr(
                Column::Stage,
                sea_orm::sea_query::Expr::value(stage_values::OPEN),
            )
            .filter(Column::Stage.eq(stage_values::LEGACY))
            .exec(db)
            .await
            .unwrap();
        assert_eq!(changed.rows_affected, 1);
    }
    let row = Entity::find_by_id("first".to_string())
        .one(db)
        .await
        .unwrap()
        .unwrap();
    assert_eq!(row.stage, stage_values::OPEN);
    #[cfg(feature = "renamed")]
    {
        assert_eq!(row.caption, "preserved");
        let changed = Entity::update_many()
            .col_expr(
                Column::Note,
                sea_orm::sea_query::Expr::value(phase.to_owned()),
            )
            .filter(Column::Id.eq(&row.id))
            .exec(db)
            .await
            .unwrap();
        assert_eq!(changed.rows_affected, 1);
    }
    #[cfg(not(feature = "renamed"))]
    assert_eq!(row.label, "preserved");
    use sea_orm::QueryOrder;
    use shelf_entities::{results::ShelfTicketView, shelf::ticket::INDEX_STAGE_ID};
    let [stage, id] = INDEX_STAGE_ID;
    let projected = Entity::find()
        .select_only()
        .column_as(Column::Id, ShelfTicketView::ID)
        .column_as(Column::Stage, ShelfTicketView::STAGE);
    #[cfg(feature = "renamed")]
    let projected = projected.column_as(Column::Caption, ShelfTicketView::DISPLAY);
    #[cfg(not(feature = "renamed"))]
    let projected = projected.column_as(Column::Label, ShelfTicketView::DISPLAY);
    let typed = projected
        .filter(stage.eq(stage_values::OPEN))
        .order_by_asc(id)
        .limit(2)
        .into_model::<ShelfTicketView>()
        .all(db)
        .await
        .unwrap();
    assert_eq!(typed.len(), 1);
    assert_eq!(typed[0].stage, stage_values::OPEN);
    let custom = Entity::find()
        .filter(Column::Stage.eq(stage_values::OPEN))
        .limit(2)
        .all(db)
        .await
        .unwrap();
    assert_eq!(custom.len(), 1);
    assert_eq!(custom[0].id, row.id);
    #[cfg(feature = "renamed")]
    assert_eq!(custom[0].note.as_deref(), Some(phase));
    use shelf_api::{persistence::DatabaseService, routers::ShelfLibraryService};
    let db_service = DatabaseService::new(db.clone(), crate::Policies::default()).with_extensions(
        crate::Adapters {
            lifetime_seconds: 600,
        },
    );
    let generated = db_service.tickets(None).await.unwrap();
    assert_eq!(generated.len(), 1);
    let worker = shelf_worker::tickets(&db_service).await.unwrap();
    assert_eq!(worker.len(), 1);
    assert_eq!(worker[0].id, generated[0].id);
    assert_eq!(worker[0].display, generated[0].display);
    assert_eq!(worker[0].stage, generated[0].stage);
    assert_eq!(generated[0].display, typed[0].display);
    assert_eq!(generated[0].id, typed[0].id);
    assert_eq!(generated[0].id, custom[0].id);
    assert_eq!(generated[0].display, "preserved");
    assert_eq!(generated[0].stage, shelf_api::models::ShelfStage::Open);
    println!(
        "Generated service and entity query agree on preserved ticket and current enum at {phase}"
    );
    println!("Typed read, filtered read and preserved ticket passed at {phase}");
}
