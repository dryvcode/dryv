# PostgreSQL incremental migrations

Activate it with `migrations.pack`:

```yaml
sources:
  packs:
    official:
      {
        repository: https://github.com/dryvcode/dryv,
        ref: develop,
        root: packs,
      }
migrations:
  pack:
    {
      $ref: "#/sources/packs/official",
      path: unit/persistence/postgres-migrations,
    }
  directory: dryv/migrations
```

The Engine plans typed changes for a selected store. This pack renders ordered SQL. A
database client supplies observations, reviews the release, applies the SQL and tracks
checksums. The included starter CLI has no `migrate` command. See the
[Engine migration workflow](../../../../docs/documentation/concepts/applications/stores-and-evolution.md#engine-migration-planning)
for the boundary between planning and execution.

The integration tests below use the Engine's `/v1/migrations/plan` and
`/v1/migrations/render` endpoints and apply the resulting SQL in a transaction to an
empty PostgreSQL database. Existing data, backfills and destructive changes need
separate review. These tests do not cover live catalog imports or release ledgers.

## PostgreSQL descriptions

Descriptions are optional. Store `namespace_descriptions` explicitly maps SQL namespace
names to descriptions; a group description never implicitly claims a database namespace.
A persisted schema's description documents its table. A schema field description documents
its column and takes precedence over the referenced primitive or temporal property's description.
A relation description documents its generated foreign-key constraint; an index description
documents its generated index. Missing descriptions never prevent generation.

The Engine carries explicitly managed descriptions separately from structural snapshots as
`comments`, with typed `namespace`, `table`, `column`, `constraint` and `index` targets.
The migration pack declares `set-comment` support and renders `COMMENT ON` after creating
objects. Description changes are transactional, non-destructive metadata changes, including
removal with `IS NULL`. PostgreSQL treats an empty description as removal; snapshots
normalize it to null. Recreated indexes and foreign keys receive their descriptions again. Text and identifiers are escaped separately; Unicode, apostrophes,
backslashes and newlines are preserved, while NUL is rejected at the boundary.

A database client must supply PostgreSQL catalog comments. Planning and verification compare
only comments owned by the applied snapshot, preserving unrelated DBA comments. Removing an authored
description retains an explicit null ownership entry while its target exists, so a later manual
comment cannot silently evade drift detection. Removed objects need no comment-removal step.
Unsupported advanced checks/exclusions still require their existing reviewed migration mapping;
description support does not bypass that integrity gate.

## PostgreSQL partition layouts

Partitioning is canonical schema storage meaning under `facets.storage.partitioning`.
Declare it in the Author SDK or Runtime IR; project usage only supplies the connection
and pack activation. The owner explicitly changed the previous usage-only placement on
25 November 2026. There is one declaration authority and no usage override or compatibility
alias. All contracts remain v1alpha1.

```ts
storage("captures")
  .primaryKey("id", "capturedOn")
  .partitioning({
    strategy: "range",
    keys: ["capturedOn"],
    partitions: [],
    series: {
      start: "2026-01-01",
      end: "2027-01-01",
      unit: "month",
      name: "captures_{year}_{month}",
    },
  });
```

LIST supports one scalar key, as required by PostgreSQL. RANGE and HASH support ordered
composite `keys`. LIST bounds use scalar `values`; RANGE bounds are ordered `lower`/`upper`
tuples with the same arity as `keys`, with inclusive lower and exclusive upper bounds.
A null endpoint or trailing null tuple components mean MINVALUE/MAXVALUE. HASH bounds
use `modulus` and `remainder`; compatible mixed moduli are checked for divisibility and
overlap. Hash layouts cannot have a default partition. Explicit `default` bounds cover
otherwise uncovered LIST/RANGE values. Nested layouts are supported up to four levels
and 1024 physical children per logical table.

A bounded calendar `series` supports day, month and year units with a positive step.
Start/end dates and name placeholders (`{year}`, `{month}`, `{day}`) are explicit. Monthly
and yearly series start on calendar boundaries; the end must align with the chosen step.
The Engine expands the series deterministically without consulting a clock. Extending the
end produces additive migration steps for future partitions. No scheduler, automatic expiry,
implicit data deletion or distributed sharding is introduced.

Primary keys and unique indexes must contain all keys in the complete partition tree.
Composite references must include the target route keys; required companion fields let
one composite foreign key preserve the authored scalar relation. Nullable companions do
not silently replace stronger scalar enforcement. Canonical validation checks names, key
resolution/types, tuple arity, bounds, calendar intervals and effective key compatibility.
Physical child names are unique within their namespace, lowercase PostgreSQL identifiers
of at most 63 characters. SQL syntax and field naming variants remain pack responsibilities.

Capable persistence packs declare `capabilities.partitioning: true`. They receive the
normalized layout at `schema.facets.storage.partitioning`, with `keys` as NameContext lists
and parent-before-child flattened partitions; an aggregate projection is also available at
`pack.connection.partitioning`. SQL packs and migrations consume the same canonical layout.

Initial and additive SQL generation, exact numeric/UUID/timezone normalization, nested
parent ordering and catalog topology verification are supported. Converting populated tables,
changing/removing bounds or keys, or adding routes beside a populated default partition
requires an explicit reviewed migration intervention and verification. The Engine never
widens keys or moves/deletes existing rows implicitly. RANGE keys currently cover numeric,
date and timestamp values; expression keys, custom collations/operator classes and tablespaces
are outside the supported typed adapter. An inherited layout cannot be overridden.

## PostgreSQL integrity evolution

The migration adapter lowers homogeneous scalar enum properties to typed column mappings
and CHECK constraints. Nullable enum fields explicitly admit null. Schema invariants support
local fields, exact scalar literals, comparisons, arithmetic and nested AND/OR/NOT expressions.
Equality uses null-safe distinctness; ordering and nullable boolean predicates use explicit
false fallbacks so SQL UNKNOWN cannot silently bypass a rule. Clock-dependent or non-local
expressions remain rejected with a reviewed-mapping diagnostic.

Snapshots carry named `checks` with typed expression nodes and exact numeric literal text,
not unchecked SQL. Packs receive bounded flat tokens and own every SQL operator, literal and
identifier. Initial/additive check generation is deterministic. Removing or replacing a check
requires an explicit reviewed intervention; the resulting constraint is validated by PostgreSQL.
A database client must supply observed checks in the same typed form. It must reject
unrecognized catalog expressions, including unsupported casts and raw nullable comparisons.
Verification compares supplied rules with the expected checks.
Rules support at most 64 levels and 4096 nodes.

Named composite `references` and `same-as` constraints lower to foreign keys and required
unconditional target uniqueness. Required companion fields permit the composite key to enforce
the scalar relation as well as its route/owner; nullable companions never silently weaken that
relation. Declared lifecycle actions are preserved and conflicting actions fail explicitly.
TypeScript `.describeConstraint(name, text)` and Python constraint `description=` arguments
preserve meaningful descriptions; `.invariant(..., description=...)` describes its generated
CHECK constraint. Descriptions can change or be removed independently of structural checks.
Advanced exclusion and acyclic rules still require their existing explicit adapter mapping.

Partition observation includes per-default-child row presence as environment evidence,
separate from structural snapshots. Additive routes beside an observed empty default can be
generated directly. A populated default, or missing row evidence on a populated table, retains
the verified-relocation intervention gate. This does not authorize implicit data movement.

## Field checks

Pack 0.1.2 declares `field-checks` alongside `add-check`. Use it with an Engine that projects
these checks. Only constraints in the migration plan become SQL.

- Text lengths use `CHAR_LENGTH`, which counts characters. Exact lengths and inclusive
  minimum and maximum lengths are supported. Integer bounds are inclusive.
- A single anchored expression such as `^[0-9a-f]{64}$` uses the `C` collation. The Engine
  accepts a fixed width from 1 through 255 and one of `[0-9]`, `[0-9a-f]` or `[0-9A-F]`.
  It also accepts `^[a-z0-9]+([.-][a-z0-9]+)*$` for lowercase ASCII names with single
  internal dots or hyphens. Other patterns need a reviewed mapping.
- A string enum array maps to `text[]`. Nonempty arrays have one dimension and start
  at index 1. Members use exact, case-sensitive equality under the `C` collation.
  Null elements are forbidden. Declared size bounds use `CARDINALITY`. An empty array
  is allowed without a positive minimum. A nullable column also admits SQL null.

With Docker and a local Engine running, set `DRYV_API_URL` to its base URL and run
`bun source/sdk/tests/integration/postgres-checks.ts` from the repository root.
The test inserts valid boundary values and requires individual invalid rows to fail
with a check violation on PostgreSQL 17.

## Workspaces integration

With the local Engine running, Docker and Cargo available, run
`bun source/sdk/tests/integration/axum-workspaces.ts` from the repository root.
The test asks the Engine to plan and render an initial migration from
`source/sdk/tests/fixtures/projects/axum-workspaces/dryv.ir.yaml`. It applies the generated
SQL in a transaction on disposable PostgreSQL 17, then calls five generated Axum routes.
The server creates a team and its owner membership together, lists the caller's memberships,
reads one organization, checks the version on rename and deletes the team with its membership.
A stale version or out-of-scope rename returns 409. Reads and deletes outside the current
workspace return 404. The test uses a separate temporary trust store and removes its container.

This fixture models a two-table subset of a hosted API. The active workspace is the test
account's only membership. The generated list query supplies that membership to the test
policies. The test supplies fixed identities, verification and freshness. It omits the identity
store, namespace handles, personal workspace creation, published pack checks and account
foreign keys. The list includes the role. The other workspace responses contain the organization
ID, name, kind and version. The generated repositories enforce record scope even when the
planner warns that the pack lacks an unconditional record-scope capability.

## Full-text indexes

Full-text reads add a GIN index on a text vector built from the ordered root fields.
The expression uses the simple configuration and substitutes empty text for null fields.
Keep it identical to the expression used by Axum repositories. Run
`bun source/sdk/tests/integration/axum-search.ts` with an Engine, Docker and Rust to
apply the migration and inspect the plan for a selective search after adding 20,000 rows.

A column with explicit, unambiguous `renamed_from` lineage and an unchanged
definition renders as a column rename. An explicitly reviewed check replacement
can use `generated_drop_check` on the intervention. The database client must
apply the reviewed replacement transactionally and verify the resulting catalog.
