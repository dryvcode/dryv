# Rust SQLite storage pack

Generates one crate that stores the contract's persistent entities in SQLite with [rusqlite](https://github.com/rusqlite/rusqlite): tables, indexes, constraints, upgrade on open, row mapping and async repository functions. It covers Schemas with `role: entity` and a `facets.storage` primary key.

Rows are the structs of the [Rust types pack](../../types/rust/README.md), so bind all three of its slots:

```yaml
storage:
  inputs:
    types_crate: my-types
    types_dependency: '{ path = "../types" }'
  bind:
    schema.types: { $ref: "#/packs/types" }
    property.enum.types: { $ref: "#/packs/types" }
    property.types: { $ref: "#/packs/types" }
```

| Input                 | Default                                        | Meaning                             |
| --------------------- | ---------------------------------------------- | ----------------------------------- |
| `crate_name`          | `dryv_sqlite`                                  | Cargo package name of this crate    |
| `types_crate`         | `dryv_types`                                   | Cargo package name of the types     |
| `types_dependency`    | `"0.1"`                                        | Cargo dependency value for it       |
| `rusqlite_dependency` | `{ version = "0.39", features = ["bundled"] }` | Cargo dependency value for rusqlite |

## Use

```rust
let db = Database::open("app.db").await?;
users::insert(&db, user).await?;
let user = users::get(&db, id).await?;
```

Each entity has `insert`, `get`, `list`, `update` and `delete`. They run on Tokio's blocking threads. The `_in` forms take a connection, so several can share a transaction inside `Database::call`. Clones of `Database` share one connection.

## Storage

- Tables are `STRICT` and named by `facets.storage.name`, else the schema name.
- Text, instants and UUIDs are `TEXT`, integers and booleans `INTEGER`, numbers `REAL`. Lists, nested schemas and other structured values are JSON text.
- The database enforces primary keys, unique and partial indexes, foreign keys with their delete and update actions, `references` and `same-as` constraints, invariants, enum values, numeric ranges, lengths and literal defaults.

## Upgrades

`Database::open` compares the file with the generated schema in one transaction. It creates new tables and indexes and rebuilds changed tables, copying their rows. It returns `Error::Migration` and changes nothing when a column would be dropped, its storage type would change, or a new required column has no default and the table has rows. A new or tighter constraint that existing rows break also fails and leaves the data as it was.

Tables removed from the contract are kept. The contract does not record renames, so a renamed field looks like a drop and an add (refused), and a renamed table starts empty. There are no handwritten migration or backfill steps and no downgrade. Indexes starting `ix_` or `ux_` belong to the pack.

## Limits

- Generation fails for `no-overlap` and `acyclic` constraints, non B-tree, operator class, full-text or null-equality indexes, generated columns, rules too nested for a `CHECK`, required single inverse relations, and two entities with one table name.
- Storage namespaces are ignored. `reference` relations get no foreign key.
- Expression defaults are not applied by the database; supply the value.
- Patterns are checked by the Rust types when a row is read or a value is built, not by SQLite.
- Inverse relation lists are read back empty, and absent ones as `None`. An optional nullable field stored as null reads back as omitted.
- Instants compare and sort as text, so use one offset (UTC). Decimals are `f64`, as in the types pack. Unsigned values above `i64::MAX` are rejected.

## Check

`bun source/sdk/checks/sqlite-pack.ts` generates a fixture, runs Clippy and round trips a real database across a contract change.
