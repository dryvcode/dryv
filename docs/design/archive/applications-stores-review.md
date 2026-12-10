# Applications, stores and approved evolution

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../README.md) before implementing or running anything.

Dryv keeps shared meaning in canonical `dryv.ir/v1alpha1`. Applications select responsibilities;
usage configuration selects packs, destinations and deployment connections. All examples extend
the current contracts in place.

## Start with an application or shared groups

An existing single-app entrypoint continues to export `dryv.app(...)`. An application can also
start before its groups:

```typescript
const api = dryv.app({ name: "api" });
const orders = api.group({ name: "api.orders" });
// orders.schemas(...), orders.operations(...), orders.policies(...)
export default api;
```

Explicit group names are canonical identities. Dryv never prepends an app name. A neutral group
can be reused by several apps without duplicating its declarations:

```typescript
const domain = dryv.group({ name: "domain" });
const database = dryv.app({ name: "database" }).groups(domain);
const api = dryv.app({ name: "api" }).groups(domain);
export default dryv.project({ name: "shop" }).apps(database, api);
```

Python uses `dryv.app("api")`, `api.group("api.orders")` and
`dryv.project("shop").apps(database, api)`. Export one project root or one existing app root.
The compiler assembles each shared declaration once; distinct declarations claiming the same
identity fail. Registration order does not rename declarations.

## Declare each side of an operation

For a shared `CreateOrder` contract, declare:

```typescript
database.provides(ops.CreateOrder);
api.provides(ops.CreateOrder).consumes(database, ops.CreateOrder);
web.consumes(api, ops.CreateOrder);
```

A consumption names both provider app and operation. The API can host an endpoint and call the
database capability with the same canonical input/output contract. Web hosts no operation merely
because it shares the domain group. A different meaning requires a different operation.

A pack activation selects `operations: provided` (default), `consumed`, or `all`. Use separate
activations and destinations for API endpoints and database clients. `application.provides` and
`application.consumes` are typed template context links. A consumed operation's effective HTTP
path uses its provider application's root. A pack selecting both sides must disambiguate when
they have different provider roots.

Engine validates provider existence, declared provision and unambiguous connections. Runtime
cycles are allowed; dependency closure uses a visited graph. Pack artifact dependencies remain
explicit and missing required artifacts are errors. Dryv does not implement network transport,
policy evaluation or orchestration automatically: suitable packs generate those capabilities;
the application's handlers supply business behavior.

Reuse existing schema projections for app interfaces. For example, a create-request projection
can pick a domain schema's writable fields, and an API validation/DTO pack can select that
projection. Use canonical expressions and policies; sharing their definitions does not choose a
language implementation or grant access to a database.

## Activate coordinated and independent apps

Root `dryv.yaml` binds a named activation to its authoring source, canonical application and packs:

```yaml
applications:
  api:
    authoring: { $ref: "#/sources/authoring/domain" }
    application: { $ref: "#/applications/api" }
    packs: [{ $ref: "#/packs/endpoints" }, { $ref: "#/packs/database-client" }]
  reporting:
    authoring: { $ref: "#/sources/authoring/reporting" }
    application: { $ref: "#/applications/reporting" }
    packs: [{ $ref: "#/packs/reports" }]
```

Declare both sources under `sources.authoring` and all listed packs/destinations normally. A pack
activation has one owning app. Independent authoring roots compile separately: matching schema
names do not merge them or create connections. Coordinated app bindings reference applications
within their shared canonical document.

```text
dryv validate --app api
dryv plan --app api
dryv generate --app api
dryv generate --app api --with-dependencies
dryv generate --app api --pack endpoints
dryv generate --store main
```

Selectors repeat and intersect. Unknown names and empty intersections fail. No selectors retains
all-enabled generation. API-only generation reads provider contracts but writes API outputs only.
`--with-dependencies` adds reachable provider apps and leaves unrelated reporting alone. Saved
plans retain selection in their resolved usage evidence; applying a plan uses its saved scope.
Partial generation does not prune unrelated outputs or refresh their approvals. Colliding output
ownership fails before workspace writes.

## Place entities in logical stores

Declare store identities in canonical authoring, for example:

```typescript
const domain = dryv
  .group({ name: "domain" })
  .facets({ storage: { namespace: "commerce", store: "main" } });
// A concrete entity uses .facets({ storage: storage("orders").primaryKey("id") }).
// storage("orders").store("operations") overrides the nearest group default.
database.accessStore("main", { write: true });
export default dryv
  .project({ name: "shop" })
  .stores({ main: {}, operations: {} })
  .apps(database, api, web);
```

Python uses `.stores({"main": store(), "operations": store()})`,
`.access_store("main", write=True)`, and storage `.store("operations")`.
Only concrete entity schemas become tables. Explicit schema store wins, then the nearest group
store default. Namespace and table remain separate from store identity. Existing unnamed
single-target projects keep their existing behavior. Multi-store persistence requires an
unambiguous store selection.

Usage supplies deployment details, never canonical schemas:

```yaml
stores:
  main:
    driver: postgresql
    database: shop_main
    runtime_env: MAIN_DATABASE_URL
    admin_env: MAIN_ADMIN_URL
packs:
  main-entities:
    source: { $ref: "#/sources/packs/examples", path: store-foundation }
    destination: { $ref: "#/destinations/main" }
    store: { $ref: "#/stores/main" }
```

Use separate activations/destinations for separate stores. Persistence packs must declare
`capabilities: {persistence: true, stores: true, references: true}` for the features they support.
Engine supplies store-scoped entities, `pack.store` and `pack.connection` with runtime environment
variable names. It does not expose administrative values to templates. A service client app does
not need a SQL connection; direct SQL apps must explicitly declare store access. Schema sharing
grants no access. Existing packs that cannot handle named stores fail rather than batch them.

## Choose relation enforcement explicitly

An existing relation retains foreign-key meaning. Same-store, cross-namespace foreign keys are
allowed. A cross-store foreign key fails with the source, target and stores; it is never silently
converted to a reference.

```typescript
field(values.Id).relation({
  target: () => customers.Customer.field("id"),
  cardinality: "many-to-one",
  enforcement: "reference",
  resolver: { application: database, operation: ops.ResolveCustomer },
});
```

A reference retains its typed target/key and emits no SQL foreign key. Its resolver must be a
provided operation of an app allowed to read the target store. Python uses
`reference_resolver(database, ops.ResolveCustomer)` with `relation(..., enforcement="reference")`.
Referenced keys must be valid unique/primary keys. SQL lifecycle actions do not acquire an
application implementation automatically; explicit operations must implement required behavior.

## Approve a portable baseline

Transient caches, saved plans and undo journals keep their existing purposes. Approved
checkpoints are durable and advance only on an explicit command:

```yaml
checkpoints:
  storage: repository # default: local
  path: dryv/.dryv/checkpoints
  track: [src/services/orders.ts]
```

Paths are relative to the root `dryv.yaml`, never a user's home or absolute checkout path.
Repository mode stores a readable index and content-addressed deterministic gzip blobs; Git
history is optional and Dryv never stages or commits them. Local mode uses the same portable
payload outside transient cache retention. Compression is not encryption. Commit repository
checkpoints only when their selected output/contracts are suitable for your repository.

```text
dryv generate --app api
dryv checkpoint approve --app api
dryv checkpoint status --app api
dryv explain change --baseline approved --app api --diff full
dryv explain change --baseline approved --app api --check
```

Generation captures used IR, ownership, configuration/input hashes, dependency evidence and
managed final output bytes after successful file/final actions. Explicit tracked files add code
history. No whole-workspace archive, environment values, credentials or tool installations are
captured. Keep tracked paths narrow. Known credential file extensions and `.env` paths are
rejected. Extra implementation files never become database schema authority.

Approval requires a successful generation whose inputs and bytes still match. Failed/cancelled
runs, dry runs, skipped actions, undo and planning never approve. Manual edits require regeneration
and successful configured checks. An app needs all its enabled packs for app approval. A store
needs its complete configured persistence outputs from one canonical source; an API-only run
cannot approve a store target. Selecting several approval scopes verifies every candidate first.

Each scope keeps its latest approved baseline. Changes to shared contracts make dependent
approvals stale without refreshing them. Explanations separate approved/current contracts,
approved/new generated output and approved/current workspace bytes. Text diffs show lines;
binary changes show hashes. File-stage formatting participates in previews; arbitrary final
commands run on actual generation, whose final bytes are retained. Put deterministic formatters
in file actions for accurate preview comparisons. `--check` leaves approvals untouched.

## Evolve PostgreSQL from an approved store

Keep four states distinct: authored contracts, approved generation, applied ledger snapshot and
observed live structure. Approving output never records a database migration as applied.

```yaml
sources:
  packs:
    official: { repository: https://github.com/dryvcode/packs }
migrations:
  pack:
    {
      $ref: "#/sources/packs/official",
      path: unit/persistence/postgres-migrations,
    }
  directory: dryv/migrations
```

Set the administrative connection URL in the named client environment variable. Dryv verifies
the configured database name and store identity. Credentials remain client-local; Engine receives
typed observations rather than a database connection.

```text
dryv generate --store main
dryv checkpoint approve --store main
dryv migrate plan --store main
dryv migrate generate --store main
dryv migrate apply dryv/migrations/main/<release-id> --store main
dryv migrate status --store main
dryv migrate verify --store main
```

Planning compares observed structure against the last applied snapshot first; drift blocks a
release. The approved target determines the changes. Empty databases get an initial plan. New
tables, nullable columns, indexes and foreign keys have ordered operations. Required columns
on nonempty tables need a verified backfill. Type changes, drops, key changes, renames and store
moves require explicit intervention; similar names never imply a rename. Store moves need a
reviewed copy/cutover procedure, with each store tracked independently.

SQL packs receive typed operations and source/target snapshots; templates render those operations
rather than infer differences. Generated release directories contain an inspectable immutable
manifest, SQL, digests, ordered steps, preconditions and checksums. Never edit a released file.

An interventions JSON file supplies explicit entries with `change_id`, `instructions`, `sql`,
`verify_sql`, `destructive` and `transactional`. Pass it to plan/generate with `--interventions`.
Each entry replaces the named operation's SQL; include the whole reviewed backfill/alter sequence.
Verification SQL must return one boolean `true`. External application work belongs in the
instructions and must be completed before that verification passes. Dryv does not execute
arbitrary application commands through the migration adapter. Destructive apply also requires
`--allow-destructive`.

Execution rechecks target, release checksums, approved identity, source state and live
preconditions under a PostgreSQL advisory lock. Transactional failures roll back and do not
advance the snapshot. Nontransactional releases persist per-step progress; every step requires
verification so a resumed run can recognize completed work without blindly repeating uncertain
SQL. There is no distributed rollback across stores. A repeated completed release is safe.

The initial PostgreSQL mapping covers text/UUID, boolean and signed 32/64-bit integer scalar
columns, scalar defaults, primary keys, ordinary indexes and foreign keys. Advanced property
constraints, precision/scale mappings, temporal/custom types, computed defaults, partial indexes,
checks/exclusion constraints and structured fields fail explicitly pending a reviewed mapping.
An intervention cannot bypass an unsupported target mapping. This conservative boundary prevents
SQL generation from silently dropping authored constraints. Live observation also rejects
unmapped types/constraints rather than pretending they match.

For an existing database, `dryv migrate adopt --store main` establishes a baseline only after
its observed structure exactly matches the reviewed approved snapshot. Adoption creates Dryv's
own `_dryv` ledger; it does not edit another framework's ledger or infer historical migrations.
Do not point the acceptance suite at a real database. Rehearse adoption on a disposable copy, review any
unmanaged objects, and keep its existing releases and production databases unchanged.

## Executable acceptance and agent workflow

The coordinated contracts under the Python compiler's
[consumer tests](../../../source/plugins/authoring/python/compiler/tests/consumers/README.md)
hold equivalent Python and TypeScript authoring for independent reporting, explicit
projection/policy/expression sharing, separate stores and operation sides. For a runnable project
with two applications, see the [store example](../../../examples/store/README.md).

Implementation tasks close after code/docs and affected typecheck/formatting gates. Record each
milestone immediately in the task checklist. Test sources belong to that code phase; execute the
regression suites, real generation and disposable-database proofs in the separately tracked final
validation phase. A completed implementation task never claims deferred tests passed. Follow the
fixture scenarios and existing typed machinery instead of reopening contract version design.

## PostgreSQL partition layouts

Partitioning is canonical schema storage meaning under `facets.storage.partitioning`.
Declare it in the Author SDK or Runtime IR; project usage only supplies the connection
and pack activation. This replaced an earlier usage-only placement. There is one declaration authority and no usage override or compatibility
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

The Client observes PostgreSQL catalog comments. Planning and verification compare only
comments owned by the applied snapshot, preserving unrelated DBA comments. Removing an authored
description retains an explicit null ownership entry while its target exists, so a later manual
comment cannot silently evade drift detection. Removed objects need no comment-removal step.
Unsupported advanced checks/exclusions still require their existing reviewed migration mapping;
description support does not bypass that integrity gate.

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
The Client parses the supported PostgreSQL catalog grammar into the same typed meaning,
rejecting unsupported casts, raw nullable comparisons and custom SQL instead of treating them
as equivalent. Verification detects changed rules, absent checks and unknown declarations.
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

## Portable execution implementations

Canonical operations, queries and schemas remain independent of deployment drivers. A Usage
store can select a backend identifier; the selected packs must advertise matching capabilities.
PostgreSQL and MongoDB reference packs implement the same ordered-query contracts with native
transaction managers/sessions. Unspecified isolation chooses the target's documented baseline;
explicit isolation and savepoint requirements never silently weaken. Same-store logical references
use `enforcement: reference` without a resolver; they are joinable and nullable when the target is
missing. Cross-store references still require an application resolver.

Use `schema.views` with `lifecycle: objects` for the dedicated PostgreSQL/MongoDB object packs.
Existing entries retain migration ownership. Query `.rules(...)` and row `.compute(...)` reuse
registered bounded expressions; nested relationships and counts retain canonical output shapes.
Materialization refresh is explicit. PostgreSQL uses materialized views; MongoDB uses persisted
aggregation results replaced through `$out`. Neither a refresh schedule nor an asynchronous
observer is inferred from a synchronous requirement.

A pack activation's `implementations` list explicitly selects an operation's placement:

```yaml
implementations:
  - operation: { $ref: "#/operations/content.Publish" }
    target: function
    namespace: content
    name: publish
  - operation: { $ref: "#/operations/content.CustomCheck" }
    target: application
    module: "@app/custom-check"
    symbol: customCheck
```

Native custom source stays outside canonical semantics. Add `provided: true` to an explicit
function/procedure binding to require an already installed invoker implementation with the JSON
ABI. Dryv observes its signature and definition instead of generating or deleting its source.
Application custom implementations bind through generated registries and native participant
interfaces. Input/output, policy, declared effect and transaction requirements remain authoritative.

Storage `.hook(...)` declares insert/update/delete timing, managed-write versus all-write
coverage and typed previous/current/change-identity bindings. PostgreSQL native triggers cover
all writes. MongoDB supplies synchronous managed-write hooks and resumable all-write after-commit
change reactions. Missing native capabilities fail explicitly. Durable after-commit execution
restores authorization; parked work requires an authorized retry. Queues, receipts and outboxes
share their owning transaction, while invalidation and publication follow the business commit.

The PostgreSQL workflow coordinator can register native MongoDB participants by canonical store.
Participants own sessions, result validation, receipts and committed transport copies. Lost
coordinator checkpoints recover participant receipts; optional workflow compensation invokes new
operations against already committed effects. No SQL connection is emulated and no transaction
spans independent canonical stores. Keep pinned plans and implementation code for retained work.

### Reference capability matrix

| Requirement                  | PostgreSQL/TypeORM                              | MongoDB driver                                       |
| ---------------------------- | ----------------------------------------------- | ---------------------------------------------------- |
| Atomic unit                  | One transaction manager                         | One native session                                   |
| Unspecified isolation        | Read committed                                  | Snapshot reads, majority writes                      |
| Explicit isolation           | Read committed, repeatable read, serializable   | Snapshot                                             |
| Savepoint recovery           | Application execution                           | Rejected                                             |
| Nested reads and counts      | SQL relationships                               | Correlated aggregation lookups                       |
| Stored views                 | SQL view                                        | Aggregation view                                     |
| Materialization              | Explicit materialized-view refresh              | Explicit full `$out` replacement                     |
| Native operation placement   | Compatible function/procedure subset            | Rejected; select application execution               |
| Synchronous hooks            | Managed writes or native all-write row triggers | Managed writes                                       |
| All-write after-commit       | Durable trigger queue                           | Resumable change streams                             |
| Native referential integrity | Explicit foreign keys                           | Rejected; logical references remain explicit         |
| Durable workflows            | PostgreSQL coordinator                          | Native participants registered with that coordinator |

Application native bindings use the same logical contracts and typed failures. Native routine
lowering currently rejects pagination, typed savepoint recovery and events/audit requiring a native
outbox adapter. Supply an explicit compatible provided routine or select application placement;
unsupported native graphs never fall back automatically. MongoDB foundations implement supported
validators and indexes, not relational enforcement or arbitrary existing data migration. Its
catalog commands record observations per object; they do not claim transactional deployment of
an entire object graph. Collection deletion and incompatible changes need reviewed intervention.

All-write hooks have no implicit end-user principal. Native PostgreSQL hooks reject operation
policies they cannot resolve; asynchronous workers receive an explicit authorization resolver.
MongoDB replacement events count as updates. A parked stream resumes from its retained token
only after operator authorization; missing history requires reviewed recovery. Retain generated
plans and matching implementation code for outstanding jobs and compensation.
