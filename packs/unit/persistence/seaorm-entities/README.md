# SeaORM Entities pack

Generates a reusable Rust crate containing SeaORM 2.x dense entity models for Dryv schemas with role `entity`.

Mappings stay target-owned:

- canonical storage name / namespace → SeaORM table / schema attributes;
- primary-key fields → `#[sea_orm(primary_key)]` in declared key order, including tuples used in `find_by_id` and `delete_by_id`;
- scalar fields → SeaORM-supported Rust scalar types;
- nullable/optional values → `Option<T>`;
- nested/record/array values without a relational mapping → JSON columns;
- owning relations → ordered source and target fields, including required compound key columns, plus `BelongsTo<...>`;
- inverse one-to-one / one-to-many relations → `HasOne` / `HasMany`;
- delete/update lifecycle → SeaORM relation actions where the canonical relation declares them.

Enums currently persist their canonical textual representation as `String`. A future typed ActiveEnum layer can be added without changing Runtime IR.

Install indexes and checks with the PostgreSQL migration pack. SeaORM table creation
does not install them.

For a partial unique B-tree index with ordinary columns and one equality between a
field and a boolean literal, the entity module also exposes a SeaQuery conflict target.
For example, a unique index on `collection` where `pending = true` produces
`conflict_on_collection_where_pending_is_true()`. The helper uses generated column
symbols and a constant predicate so PostgreSQL can infer the index even with a generic
prepared plan. The caller chooses the update or ignore action. Other predicates and
custom operator classes have no helper. Use an explicit query for those cases.
Generation fails if two targets would produce the same function name.

**Provides:** `schema.persistence`.

When the contract names stores, select the PostgreSQL store on this activation. Generate the migration separately. The [worker example](../../../../source/sdk/tests/fixtures/projects/axum-mixed/worker) uses generated entity and column symbols in a bounded query. It also ranks visible rows through a compound inner join and an optional second hop, using the generated relations, bound values and explicit null ordering. It has no HTTP dependency. Run `bun source/sdk/tests/integration/axum-mixed.ts` with a local Engine and Docker to exercise it on PostgreSQL.

Enable `query_results: true` to generate named `FromQueryResult` rows for
flat scalar schemas with `from_query`. Use the row's associated alias constants
with SeaORM `column_as` and `into_model`. Nested or unsupported codec shapes
do not produce a flat row. The typed selection remains available through
`schema.from_query` for other renderers. Use generated field value modules
such as `stage_values::OPEN` for text enum filters and updates.

A full B-tree index exposes its ordered columns as an array, for example
`INDEX_STAGE_ID`. These constants describe keys. They do not force a planner
to use the index. Entity identifiers follow the authored physical spelling
even when Rust fields use snake case. The mixed worker selects two occurrences
of the same entity with `join_as` and binds each nullable projection to its own
alias. Scalar result rows use storage values, including text for enum values,
decimal numbers and temporal types. Decode the API model at the service boundary.

PostgreSQL stores an unqualified integer as `integer`. SeaORM uses `i32`
for that column and `i64` for an explicitly 64-bit integer. Use the field's
storage type when constructing an entity or decoding a direct projection.

Entity modules live under `entities/<group>/<schema>.rs`. Import the generated module through its group, for example `entities::catalog::book`. The physical table name stays in the storage facet.
