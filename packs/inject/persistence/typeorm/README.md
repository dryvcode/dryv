# TypeORM entities pack

Generates TypeORM entities from schemas with the `entity` role.

| IR                                                     | Generated                                                                                                                                                                                                      |
| ------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `facets.storage.name` / `namespace` (or group default) | `@Entity({ schema, name })`                                                                                                                                                                                    |
| `facets.storage.primary_key`                           | `@PrimaryGeneratedColumn("uuid")` for system uuid keys, else `@PrimaryColumn`                                                                                                                                  |
| `facets.storage.indexes`                               | `@Index(name, [...], { unique })`                                                                                                                                                                              |
| schema invariants (`form`)                             | `@Check("chk_<schema>_<invariant>", "<sql>")`; opaque rules get a comment instead                                                                                                                              |
| primitive fields                                       | typed columns: `uuid`, `varchar(max length)`, `text`, `integer`, `bigint`, `numeric(p, s)`, `double precision`, `boolean`                                                                                      |
| money in minor units, 64-bit integers, decimals        | `bigint` / `numeric` with `ColumnNumericTransformer` (Postgres returns them as strings)                                                                                                                        |
| enums                                                  | `type: "enum"` with the generated enum                                                                                                                                                                         |
| temporal                                               | `date`, `time`, `interval` or `timestamptz`                                                                                                                                                                    |
| geometry                                               | PostGIS `geometry` with the declared shape, dimensions and SRID, typed as TypeORM’s GeoJSON `Geometry`                                                                                                         |
| stored generated field                                 | read-only TypeScript property excluded from inserts and updates                                                                                                                                                |
| records, composites, unknown, embedded schemas         | `jsonb`                                                                                                                                                                                                        |
| `relation` (many-to-one / one-to-one)                  | the FK column plus `@ManyToOne`/`@OneToOne` + `@JoinColumn`, with `onDelete`, when the target entity is generated; otherwise the scalar column remains and a source comment says the FK/navigation was omitted |
| `related`                                              | `@OneToMany(() => Other, (item) => item.<thisSchema>)`                                                                                                                                                         |

The TypeORM pack maps ordinary btree indexes and partial btree indexes with a direct `IS NULL` or `IS NOT NULL` predicate. PostGIS indexes and more complex partial predicates are managed by PostgreSQL migrations. The generated pg-mem suite uses a test stand-in for PostGIS column types.

Column names follow the `naming_strategy` input (`snake`, the default, or `camel`). Descriptions on primitive properties become column comments.

This pack only creates TypeORM relations when it can resolve a generated target entity in the same
pack plan. A semantically valid Dryv relation may target a Schema outside the selected entity output;
in that case the generated field stays scalar and the emitted source comment makes the missing ORM
relationship visible. Include the target Schema in the persistence selection when the database FK is
required.

**Provides:** `schema.persistence` (entities) and `property.enum.types` (enums).

## Use it

Activate `inject/persistence/typeorm` under `packs` in your `dryv.yaml`, from a pack source that points at a Dryv checkout; [Using a pack](../../../README.md) shows the source, destination and activation entries.

## Slots

- provides `schema.persistence`
- provides `property.enum.types`

## Generated tests

`common/schema/entities/testing/entities.integrity.spec.ts` (Vitest) synchronizes every entity into an in-memory Postgres (pg-mem) and checks each against its contract: table, columns with nullability and primary keys, foreign keys, indexes, and rejection of rows missing required columns.

**Layout.** Entities are written under `<group>/schema/entities/`, with shared helpers and the integrity spec under `common/schema/entities/`, so schema code stays apart from feature logic.

**Tests.** The integrity spec is written to the `test` output slot, so a project can keep tests outside its source folder. Map it with `destinations.test`.

## Use cases

Bind this pack as `operation.usecase` and each HTTP operation gets `<group>/features/<feature>/<operation>.use-case.ts`: an injectable class whose `execute(input)` builds one typed query-builder query from the operation's read plan. No plan is parsed at runtime. Conditions use named parameters, `LIKE` input is escaped, and an optional filter left out is skipped (or matches empty, as the contract says).

Verified by generating a small contract and running the output with `tsc` and Vitest against pg-mem: filters, text match, paging bounds, `most`, one-row failure, grouped and distinct reads, dynamic sort, search and select.

`execute(input, caller)` receives a typed `Caller` (`common/server/persistence/caller.ts`): the values the operation's policies produced. Policy-sourced values and record scope on the operation's own record read from it; a missing or blank value is a 403.

Not rendered yet (generation fails with a clear message): full text, summaries over relations, scopes through relations or with alternatives, owner assignment and every write. `tests/fixtures/run.sh` reruns the conformance check.
