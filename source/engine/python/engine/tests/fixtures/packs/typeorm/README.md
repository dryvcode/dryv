# TypeORM entities pack

Generates TypeORM entities from schemas with the `entity` role.

| IR                                                     | Generated                                                                                                                 |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| `facets.storage.name` / `namespace` (or group default) | `@Entity({ schema, name })`                                                                                               |
| `facets.storage.primary_key`                           | `@PrimaryGeneratedColumn("uuid")` for system uuid keys, else `@PrimaryColumn`                                             |
| `facets.storage.indexes`                               | `@Index(name, [...], { unique, where })`; boolean predicates use the projected comparison form                            |
| schema invariants (`form`)                             | `@Check("chk_<schema>_<invariant>", "<sql>")`; opaque rules get a comment instead                                         |
| primitive fields                                       | typed columns: `uuid`, `varchar(max length)`, `text`, `integer`, `bigint`, `numeric(p, s)`, `double precision`, `boolean` |
| money in minor units, 64-bit integers, decimals        | `bigint` / `numeric` with `ColumnNumericTransformer` (Postgres returns them as strings)                                   |
| enums                                                  | `type: "enum"` with the generated enum                                                                                    |
| temporal                                               | `date`, `time`, `interval` or `timestamptz`                                                                               |
| records, composites, unknown, embedded schemas         | `jsonb`                                                                                                                   |
| `relation` (many-to-one / one-to-one)                  | the FK column plus `@ManyToOne`/`@OneToOne` + `@JoinColumn`, with `onDelete`                                              |
| `related`                                              | `@OneToMany(() => Other, (item) => item.<thisSchema>)`                                                                    |

Column names follow the `naming_strategy` input (`snake`, the default, or `camel`). Descriptions on primitive properties become column comments.

**Provides:** `schema.persistence` (entities) and `property.enum.types` (enums).

**Test:** `bun source/sdk/checks/packs.ts typeorm` renders `tests/fixture` (a commerce model), typechecks it against `typeorm`, and checks the registered metadata: tables, column types, checks, indexes and both relation sides.

Generated imports use configured destination import addressing when provided, otherwise the `#root/*` project-root alias. Configure that alias in TypeScript and the runtime/bundler (for example `"paths": {"#root/*": ["./*"]}`). Parent-relative imports are forbidden.
