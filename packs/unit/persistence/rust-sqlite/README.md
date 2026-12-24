# Rust SQLite storage pack

Generates one crate that stores the contract's persistent entities in SQLite with [rusqlite](https://github.com/rusqlite/rusqlite): tables, indexes, constraints, upgrade on open, row mapping and async repository functions. It covers Schemas with `role: entity` and a `facets.storage` primary key.

With named stores, select a store using the `sqlite` driver. A mismatched driver stops planning.

Every entity module exposes a typed Key. Call seek with a nonzero limit, a direction and an optional complete key. The next page starts strictly beyond that key, even if its row was deleted. For a stable view across multiple reads, call seek_in on one transaction. This low-level key is for trusted callers. Apply authorization and bind any external pagination token to the request in the service.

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
- The database enforces primary keys, unique and partial indexes, foreign keys with their delete and update actions, `references`, `same-as`, `no-overlap` and `acyclic` constraints, invariants, enum values, numeric ranges, lengths and literal defaults.

## Upgrades

`Database::open` compares the file with the generated schema in one transaction. It renames tables and columns, creates new tables and indexes, and rebuilds changed tables, copying their rows. It returns `Error::Migration` and changes nothing when a column would be dropped, its storage type would change, or a required column would be left without a value. A new or tighter constraint that existing rows break also fails and leaves the data as it was.

A rename is recorded in the contract: `renamed_from` on a field, or `facets.storage.renamed_from` for the table name. The hints can stay; once applied they match nothing. Without a hint a renamed field looks like a drop and an add (refused), and a renamed table starts empty. Generation fails when a table is renamed from a name an entity still uses, and an upgrade is refused when both the old and the new table exist.

Data the contract cannot derive is written by hand, for example for a new required column without a default:

```rust
let db = Database::open_with("app.db", |connection| {
    connection.execute("UPDATE writers SET handle = lower(name) WHERE handle IS NULL", [])?;
    Ok(())
})
.await?;
```

The function runs inside the upgrade transaction, only when tables of an existing database are added or changed. Renames are done and new columns exist by then, without their constraints (a new column with a default already holds it). It may run again at a later upgrade, so make it safe to repeat, and it must not end the transaction. An error undoes the whole upgrade.

Tables removed from the contract are kept. There are no downgrades. Indexes starting `ix_` or `ux_` and triggers starting `tg_` belong to the pack.

## Constraints

`no-overlap` and `acyclic` are enforced by `AFTER INSERT` and `AFTER UPDATE` triggers; rows that already exist are checked when a trigger is added or changed. `no-overlap` compares instants as points in time (millisecond precision) and other bounds by value. `acyclic` needs a single-column primary key.

## Limits

- Generation fails for non B-tree, operator class, full-text or null-equality indexes, generated columns, rules too nested for a `CHECK`, required single inverse relations, and two entities with one table name.
- Storage namespaces are ignored. `reference` relations get no foreign key.
- Expression defaults are not applied by the database; supply the value.
- Patterns are checked by the Rust types when a row is read or a value is built, not by SQLite.
- Inverse relation lists are read back empty, and absent ones as `None`. An optional nullable field stored as null reads back as omitted.
- Instants compare and sort as text, so use one offset (UTC). Decimals are `f64`, as in the types pack. Unsigned values above `i64::MAX` are rejected.

## Check

`bun source/sdk/checks/sqlite-pack.ts` generates a fixture, runs Clippy and round trips a real database across a contract change with renames and a backfill.

## Cargo workspaces

Set `workspace_dependencies: true` when the generated crate is a workspace member. It then takes your types crate from the root `Cargo.toml`, so no dependency strings or relative paths are needed in `dryv.yaml`:

```toml
[workspace.dependencies]
my-types = { path = "crates/types" }
```

## Filtered pages

With a storage lookup by `authorId` and `status`, ordered by `views`, the repository provides `ByAuthorIdStatusOrderByViews`. Its `seek` and `seek_in` methods bind the typed filter and an optional exclusive key. The corresponding `ByAuthorIdStatusOrderByViewsKey` includes the order fields followed by any missing primary key fields. Fields fixed by the filter are omitted from the key. The index follows the same order. A matching unconditional index can serve the lookup. A soft-delete field restricts the lookup to live rows.

Filters support stored scalar values, including SQL null. Seek order fields must be stored, required and non-null. Use one transaction for a stable view if order values can change. Keep the filter and direction bound to any public continuation.

Entity modules live under `entities/<group>/<schema>.rs`. Import the generated module through its group, for example `entities::catalog::book`. The physical table name stays in the storage facet.


## Generated operation services

Set `rpc_services: true` on a storage activation with an explicit SQLite store. Bind `operation.implementation` from the Rust RPC server to that activation. The execution functions under `operations` accept a database and typed inputs. They have no transport dependency. The server adapts typed calls to the same functions.

This path supports local scalar projections with required input equality filters, bounded ordered lists, single-row lookups with declared missing failures, input-driven creates, primary-key conflict actions, and non-returning guarded updates and deletes. A lookup checks up to two rows to detect a cardinality error. Selecting zero rows in a guarded write follows the declared missing behavior. Updates and deletes check affected counts inside an immediate transaction. The operation fixture races a separate client connection against a direct call and reopens the file to check the winner.

For a one-hop collection, select child fields and declare their order. A correlated subquery loads the collection with the parent in a single statement. Counts and existence checks over the same relation preserve the parent limit. Use a supporting index beginning with the child foreign key. Nested collections, child predicates, composite joins and soft-deleted child targets currently fail planning.

A keyed page must expose both rows and the next continuation. The query order ends with the complete primary key. Each cursor refers to a private entry on the open SQLite connection, with a limit of 1,024 entries. Reopening the database invalidates those cursors. A continuation checks the operation, caller, effective scope and input filters. The page size can change within its declared bounds. The saved ordering tuple remains usable if the previous last row disappears. Pages are separate snapshots. Changes to sort keys can move records between pages.

For protected calls, use the generated dispatcher with a live authority. An authenticated operation may constrain local columns with required primitive policy values. The dispatcher passes the verified scope separately from input. Reads and guarded updates and deletes use those values in SQL. Direct repository access is privileged. Do not accept scope values from an untrusted caller.

A batch selects a bounded list of primary keys in a single immediate transaction. An unscoped batch can publish a payload-free at-most-once notification after commit. A rollback calls no publisher. A process failure after commit can lose the notification. Use an independent durable delivery mechanism if the contract requires retries.

Optional nullable assignments distinguish omission from clearing a value. A soft delete sets a nullable UTC millisecond marker using the database clock. The generated read and write predicates exclude removed records unless the read explicitly includes them. The executor declines unsupported isolation, multi-step transactions, lossy decimals, richer policy combinations and delivery guarantees during planning.
