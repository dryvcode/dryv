# Typed NestJS persistence

This opt-in pack generates a use case per HTTP operation with a declared query or mutation, plus a PostgreSQL runtime for TypeORM. Bind `schema.validation` to class-validator DTOs. Bind its `operation.usecase` provider into the official NestJS server pack. Configure the destination imports alias as shown in the fixture. Register `PersistenceRuntime` with an explicit factory over `new StoreConnections(new Map([[canonicalStoreName, new TypeOrmConnection(selectedDataSource)]]))` and register a request-scoped `PersistencePolicyResolver` that evaluates the operation's declared policies; no global connection, migrations or schema synchronization run at application startup.

The Engine owns the validated, named persistence plan. The pack embeds that plan as a TypeScript literal checked with `satisfies Plan`; templates do not parse JSON or expand nested selections to a fixed depth. The runtime renders SQL locally and binds all data values. Canonical quoted storage names and the explicit snake/camel column option control identifiers. Recursive correlated selections support nested to-one/to-many results and counts without root-row duplication. Reads enforce trusted policy scope, ordering, missing failures, bounded windows and separate total counts. Composite relation companions are projected as typed join pairs, so country-partitioned nested selections do not join on a partial key. Geometry fields use GeoJSON at SRID 4326; other SRIDs require an explicit adapter. Outputs pass through generated DTO validation.

The runtime requires a `TrustedContext`. Generated use cases resolve it through the injected request-scoped `PersistencePolicyResolver`, or accept an explicit trusted second argument for application orchestration. The application policy adapter supplies the principal and declared policy values; controllers must never populate it from request bodies. Policy scope is conjoined with ordinary selectors and cannot be overwritten by mutation inputs. Missing policy values fail closed. All input and policy values participate in cache keys, including country and language when declared by the application. The principal always participates. Project contracts own language fallback and localized response schemas.

Writes support explicit create, update, hard-delete and soft-delete assignments, omitted versus null patches, generated UUID/time assignments, database defaults, returning projections, missing failures and SQLSTATE failure mappings. Every write runs inside an owned TypeORM transaction, including multi-row rejection rollback. Caller-managed transactions are deliberately not accepted: commit and cache invalidation belong to the same runtime boundary. Cache generations increment only after successful commit. A concurrent read may populate an old generation, which later reads cannot reach. Cache transport failures propagate; applications must choose their retry/idempotency policy explicitly.

`RedisCache` takes a tiny command adapter and a required project/store prefix. Adapt an existing Redis client's raw command method, without exposing its untyped replies elsewhere. TTL uses Redis `EX`. Invalidation increments an operation generation; no wildcard deletion is required. Pack registration, the Redis client and policy evaluation are application-owned.

`PersistenceContext.selections` also exposes preorder identities and parent indices for packs that prefer generating individual nested loaders. This finite context has no template nesting cap. `document` remains the full typed-plan transport for runtime interpreters.

The runtime fails on unsupported canonical operators instead of silently substituting SQL. It does not execute durable events, retries, workflows or geometry transformations. Those require explicit runtime infrastructure; table descriptions and partition DDL remain owned by the SQL migration pack.

Async execution, retries, idempotency, required audit and emitted events are explicit runtime feature requirements in the typed plan. This pack rejects unsupported requirements before executing SQL. TSK-1CBB67459735 tracks durable execution separately from layout generation.

Canonical named stores are dispatched through `StoreConnections`; missing registrations fail before SQL. A direct connection is accepted only for unscoped fixture plans. Store identity also participates in cache keys. Applications register the connection map explicitly; the runtime never guesses a database from schema names.

## Transactional queries

`transactionQuery({store, isolation?, readOnly?})` declares an explicit transaction variant in
v1alpha1's existing Query registry. `.input(schema).output(schema).steps(tx => result)` builds an
ordered symbolic program. `tx.call(name, operation, input)` invokes database-backed operations;
`tx.evaluate`, `tx.require` and `tx.branch` reference named expressions. `tx.savepoint` contains
optional work and an explicit list of typed failures that allow continuation after local rollback.
The callback executes only while authoring, never against a database. Use named expressions
instead of JavaScript/Python conditionals over symbolic values. Python provides `transaction_query`
with matching builders and explicit symbolic `.at(...)` paths.

Expose the registered Query through an Operation with matching input/output schemas and
`.query(queryRef)`. Existing `.timeout`, `.retry`, policy and idempotency declarations remain on
that operation. Named-schema input via Python `.inputs(schema)` now lowers to canonical
`input.schema`, matching TypeScript. All formats remain v1alpha1.

The PostgreSQL runtime uses one TypeORM transaction manager for ordered reads and writes.
Nested transactions join it, sharing the store and isolation requirement. Supported isolation
values are `read-committed` (default), `repeatable-read`, and `serializable`. Read-only programs
reject writes, emitted events and invalidations. Shared read caches are bypassed inside a unit;
all result/input schemas are checked against generated canonical JSON schemas. Parent operation
and child operation policies, input checks and trusted scopes still apply.

A failed unit rolls back all of its SQL. Savepoint rollback discards its values, nested event
buffer and invalidations; only declared typed failures recover. Named values from a savepoint
or conditional branch cannot escape that scope. Serialization failures (40001) and deadlocks
(40P01) retry the complete outer transaction within its declared attempt budget. Business
failures and uniqueness failures are not automatically classified as concurrency retries.
Mapped `PersistenceFailure` values retain the PostgreSQL `sqlstate` and original `cause`.

Emitted events require the explicitly registered durable adapter. Child and root outboxes and
receipts share the participant transaction. Cache invalidations run after commit and use the
committed receipt during recovery. A read-only durable query executes its read-only snapshot
first and records its result separately; it has no atomic business writes or outbox effects.
External calls, asynchronous dispatch, waits and workflow forks cannot run inside the unit.
Cross-store calls and recursive programs are rejected before generation.

Packs consuming transactional persistence plans must declare
`capabilities: {transaction_queries: true}`; other persistence-plan consumers fail closed.
The opt-in pack adds Ajv 2020 validation alongside TypeORM. Application integration still owns
connections, Redis, policy evaluation and migrations. SQL rollback cannot undo a previously
committed workflow step; use the execution pack's optional compensation policy for that case.

## Typed custom participants

Custom operation effects remain canonical requirements, separate from implementation source.
`PersistenceRuntime` accepts an optional fifth argument mapping operation identities to typed
`CustomOperationHandler` implementations. A handler receives validated input, trusted policy
context and the ambient transaction connection; all database work must use that connection.
Declared output is checked before commit. Missing handlers fail explicitly. External effects
cannot be declared as transaction participants. Application integration owns registration;
no code is inferred from module names or operation names.
