# Durable events and workflows

Opt-in NestJS execution pack. The Engine owns the canonical `v1alpha1` plan, value schemas,
workflow validation and infrastructure snapshots. This pack owns PostgreSQL ledger syntax,
Redis Streams transport and NestJS adapters. The application owns credentials, policy resolution,
external effects, process supervision and retention scheduling.

## Declare and generate

Declare `Store.execution: {namespace: execution_main}` on every participating PostgreSQL store.
Declare `Application.execution: {store: {$ref: '#/stores/control'}, workflows: [...]}` and explicit
write access to the coordinator and participant stores. Use the normal PostgreSQL migration
planner/pack to create the infrastructure. Registration never creates tables or synchronizes DDL.
The namespace must be explicit and must not collide with application storage.

Map the `plan` template to the application root and select `execution.document`,
`execution.schema_document`, `execution.record_schema_document` and `execution.digest` in
its context. Map static `runtime/` files to the desired module location. Configure aliases
`#dryv-execution/execution-plan` to the generated plan and `#dryv-persistence/*` to the
persistence runtime. Static runtime files use same-directory imports. Install the manifest
runtime dependencies plus the PostgreSQL driver and a Redis client implementing `RedisCommands`.

TypeScript authoring exposes `eventInput`, `eventOutput`, `eventPolicy`, `eventLiteral`,
`eventObject`, operation `.emission(event, mapping)`, application `.execution(store, ...workflows)`,
`forkStep(join)`, `joinStep(fork, mode)` and wait `.correlate(eventPath, source)`.
Python exposes the corresponding snake_case helpers. Canonical YAML is equally supported.
Missing event-payload bindings fail generation; payload-free events emit null.

## Application integration

Register `ExecutionModule.register` with explicit named store connections, an existing
`PersistenceRuntime`, policy adapter, idempotent external handler registry, Redis command adapter
and `WorkerOptions`. Run `ExecutionWorker.run(signal)` in a supervised worker process.
The application-owned CLI can call `executionCommand` for work, status, retry and cancel.
Retry and cancel require authorization returning an actor plus a nonempty reason; actions are
persisted. No administrative HTTP endpoints are generated.

`PolicyAdapter.capture` stores an origin, never previously granted policy decisions.
`restore` must freshly authenticate/authorize each operation, including retries; `guard`
evaluates each transition using trusted application policy logic. Include country, authentication
scope and language in origin attributes where these affect identity. External adapters must
explicitly declare `idempotent: true` and enforce the supplied stable key themselves. They must
honor cancellation where supported. Exactly-once delivery to arbitrary external systems is
not promised.

Use `submit` for eventual asynchronous operation results and inspect the durable job record.
The existing synchronous persistence wrapper does not invent an HTTP 202 response or alter
operation output contracts. Reads/writes inside durable steps use the normal persistence planner.
Generic audit requirements still fail closed until an explicit audit adapter exists.

## Delivery and recovery

Mutation, validated event payloads, participant receipt and event outbox share a transaction.
A later coordinator checkpoint is separate when stores differ. Recovery reuses the committed
participant receipt, including after a worker dies between these commits. Cache invalidations
run after the participant commit and are retried before the coordinator completes the job.

Redis Streams carry wakeups. PostgreSQL remains authoritative. Relay retains/repeats an outbox
until the destination inbox or terminal job record confirms receipt, so Redis loss is recoverable.
Consumers recover pending messages with XAUTOCLAIM and ACK only after durable intake or job
handling. Infrastructure failures remain pending. Malformed transport is quarantined with a
bounded payload. Job claims use leases, heartbeats and optimistic fences; stale workers cannot
advance a checkpoint. Use distinct consumer names, the same group per application, and compatible
lease/heartbeat values. Redis 6.2 or newer is required for XAUTOCLAIM.

Attempts are persisted before execution so process crashes count against the budget. A completed
participant receipt can still finalize a checkpoint without repeating its committed effect.
Retries use the canonical attempt/backoff contract and park after exhaustion. Authorized retry
resets the failure budget; cancellation fences future execution. An external effect already in
flight can still finish. Its receipt remains evidence of that effect. There is no automatic undo.

Each workflow step commits durably. Structured reciprocal forks and joins define parallel regions.
`all` waits for eligible branches. `first-success` resumes immediately on the first successful
arrival, suppresses future losers and records effects already running. Bind every race output for
each branch. An all-join output cannot depend on a guarded branch that may be absent. Nested
workflows share a root advisory lock for checkpoint changes; business/external execution is
outside that lock. Ordinary transitions require exactly one eligible successor.

Waits explicitly correlate non-null scalar payload paths against typed workflow values. Events
received after run creation are buffered before a wait activates and may wake multiple matching
runs. A run/step/event consumption receipt prevents loop replay. PostgreSQL time orders deadlines;
wait completion and timeout serialize through the same root lock. Timeouts park for operator retry.

Plans are immutable exact JSON documents identified by SHA256. Workers load the pinned document
for old work rather than combining old state with new generated definitions. Keep handlers and
store connections needed by retained old plans available during deployment. Never remove a
registered plan while retained state references it.

`executionMetrics` returns database aggregates by store, table and status. Alert on parked work,
old pending items, expired leases and growing outboxes. `pruneAcknowledgedOutbox` removes only
completed transport copies older than an explicit past cutoff. Receipts, inbox, workflow history,
action evidence and pinned plans remain retained; define a separate reviewed archival policy
before removing these recovery authorities. Back up PostgreSQL and its pinned plans together.

## Validation

The test sources build SQL and plan schemas through the real Engine and PostgreSQL pack, then
exercise the generated runtime against disposable PostgreSQL/Redis. Run affected source formatting
and typechecks first. Set `DRYV_EXECUTION_TEST_URL` and `DRYV_REDIS_TEST_URL` to dedicated disposable
services, generate `tests/.dryv/proof.ts` with `tests/prepare.py`, then run `bun test` from `tests`. The repeatable entry point is `tests/check.sh`: it checks source
formatting/types before generation, compiles the generated module and runs the live suite.
`tsconfig.source.json` checks original template sources even in a clean checkout.
The suite creates and drops its own random database. Never target an application database.
Historical proofs for persistence or partitioning do not prove durable execution; record these
results separately in the linked Task validation record.

## Transactional queries and optional compensation

A workflow can invoke an operation backed by a `transactionQuery`. The entire ordered query
program is one same-store effect, with its own SQL rollback boundary. The worker uses one
participant connection and records successful results, nested outboxes and invalidations before
checkpointing the coordinator. Existing external operations remain separate durable steps.

A step may declare `.compensate(undoOperation).input(index, source)`. Workflow `.onFailure('compensate')`
opts into unwinding committed effects after failure; `.onCancel('compensate')` chooses undo on
an authorized cancellation; `.onRaceLoss('compensate')` adds cleanup of losing race branches.
Python exposes `compensate`, `on_failure`, `on_cancel`, and `on_race_loss`. All declarations are
optional. Existing defaults remain park-on-failure, cancel-without-undo and retain-race-effects.

Recovery freezes future forward execution in its scope, reconciles started effects and traverses
committed work in reverse dependency order. Undo operations use their own policies, stable
idempotent receipt keys and retry budget. Durable `recoveries` records retain done/uncompensated
step identities, pending jobs and errors. Missing undo handlers produce `partially-compensated`;
fully undone work produces `compensated`. Failed undo jobs park the recovery until an authorized
retry. For unknown outcomes after an expired lease, recovery parks and identifies the original
job; an authorized retry reconciles it using the same stable effect key before undo continues.

A nested workflow with an explicit undo is treated as one committed unit. Otherwise recovery
traverses its effects. Race cleanup has its own recovery record and preserves immediate winner
continuation. In-flight loser effects can finish and are reconciled before undo. Undo is new
business work, not restoration of a database snapshot; adapters must respect concurrent changes.
No SQL transaction spans Redis, external services or separate canonical stores.

On heavily loaded hosts, set `DRYV_EXECUTION_PROOF_TIMEOUT_MS` to an explicit larger per-test
wall-clock budget (minimum/default 30000). This only changes the test runner budget; operation
timeouts, retry limits, leases and compensation behavior remain as declared. The event proof
drains bounded recovery batches before checking its fresh message, as a real consumer would.

An outbox relay batch publishes each selected record at most once, even if receipt deadlines
expire during a slow batch. A later tick can retry undelivered records; stable receipt/inbox
identities still deduplicate execution. Batch-local exclusion does not acknowledge delivery.
