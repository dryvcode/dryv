# Axum backend pack

Generates a reusable Rust library for Dryv HTTP operations using Axum and serde.

The generated boundary is intentionally split:

- **models/enums** represent Runtime IR values;
- **service traits** describe handwritten business behavior;
- **routers** own HTTP extraction and response mapping;
- **ApiError** is the handwritten-service error surface translated into Axum responses.

## HTTP mapping

| Runtime IR binding | Axum mapping                                      |
| ------------------ | ------------------------------------------------- |
| path               | `Path<T>`                                         |
| query              | generated `Query<T>` extractor struct             |
| query-object       | `Query<Model>`                                    |
| header             | `HeaderMap` + typed parsing                       |
| precondition       | One strong `If-Match` tag as an optional revision |
| cookie             | `HeaderMap` + explicit cookie parsing             |
| body               | `Json<T>`                                         |
| form               | `Form<T>`                                         |
| multipart          | typed `http::Upload` parts with optional metadata |

The router passes the unquoted revision to the service and rejects malformed or multiple tags. The service must compare it with the stored revision inside the write transaction and return `412 Precondition Failed` on a mismatch. For a response with `entity_tag`, return an unquoted revision in that field. The router quotes it in `ETag`.

A file travels in a named multipart field or as the sole bytes body. The service receives
`http::Upload { media_type, bytes }`. The router checks the declared media type against exact
types and wildcards such as `image/*`. A missing or disallowed type returns 415. The application
still needs to verify the actual contents before using them. A file over its byte limit returns 413. Multipart fields use their bound names. File arrays repeat the part, text travels as UTF-8
and other metadata travels as JSON. Unknown or duplicate scalar fields return 400.

Axum buffers bytes bodies. Multipart files are read in chunks and retained in memory.
A bytes limit sets the maximum raw request size. Multipart requests allow 2 MiB for overhead
and metadata plus the declared file limits, multiplied by the declared maximum counts.
When no maximum count is declared, the extra budget covers one file per binding.
Without declared limits the Axum default applies. Run
`bun source/sdk/tests/integration/axum-uploads.ts` to exercise generated Rust and TypeScript
clients against a generated Axum server on loopback.

Successful output mappings preserve their declared HTTP status. Handwritten services return `Result<T, ApiError>` and report a declared failure as `Err(DeclaredFailure::WorkspacesNameTaken.into())`; the router gives it the status the operation maps with `map_failure`. A declared failure without a mapping stays 500.

The router builds response headers from fixed strings or required string fields of a single
result. A 303 redirect can use the result for both `Location` and a session cookie while
sending no body. A malformed header value produces a 500 without the redirect or cookie.
The application must verify the destination against its allowed redirects. Header parsing
alone does not authorize a destination. An array result can supply fixed headers only.
Issued cookie fields and explicitly excluded fields are omitted from JSON responses.
Each present, nonempty value produces its own secure, HTTP-only `Set-Cookie` header with
its declared lifetime and SameSite policy. Missing values leave existing cookies untouched.
Use `clear` for distinct cookies that should expire. The router builds the full header set
before sending anything. An invalid value discards the entire set. The service must enforce
mutual exclusion when issuing two credentials together would be unsafe.

Rust types stay pack-owned mappings. Primitive values use `String`, `bool`, `i64`, `f64`; records of primitives use typed `HashMap<String, T>` and other records `HashMap<String, serde_json::Value>`; unknown/dynamic and currently unsupported generic/composite forms use `serde_json::Value`. Optional/nullable fields use `Option<T>`; serde alone cannot distinguish a missing required-nullable property from an explicitly null property, so that limitation remains visible rather than becoming new Runtime IR meaning.

Enums use custom serde implementations so string, numeric and boolean canonical enum values can all round-trip instead of assuming Rust variant names are wire values. Rust keywords are escaped or suffixed only in generated identifiers; serde keeps semantic field names on the wire.

**Provides:** `schema.types` and `property.enum.types`.

Set the `crate_name` input to customize the generated Cargo package name. Implement the generated service trait for your application and pass an `Arc` of that implementation to the generated router builder. The application owns authorization, SQL, transactions, and the conversion from domain failures into `ApiError`.

For the shared fixture, the trait is `CoreUserManagementService` and the router builder is `build_core_user_management_router`. Both are exported from the generated crate's `routers` module.

Set `repositories: true` to generate PostgreSQL execution for operations bound to named queries
or mutations. `persistence::DatabaseService<P>` implements the generated service traits. Supply a
SeaORM connection and `PolicyEvaluator`. For authenticated routes the generated middleware
obtains the verified `Caller` from the application's guard. Each request validates inputs and
checks, then obtains trusted policy values and executes in one transaction. Collections are batch loaded after paging root rows; counts and total matching
roots use the same snapshot. Write selectors and root reads always include authored trusted scope.
Writes and returning projections commit together; validation/SQL/decoding failures roll back.

Patch DTOs use `Option<Option<T>>` when a field is optional and nullable. The custom JSON extractor
validates the original body before serde can erase an explicit null. Failure variants and Python
SDK error classes share stable authored codes. Responses use `{code, message, issues?, payload?}`;
SQLSTATE and structured database metadata select explicit declared mappings. Unknown failures
are logged and return a generic 500. An unbound operation still requires a service implementation.
With the default `repositories: false`, the application implements the service trait.

Run `bun source/sdk/tests/integration/axum-workspaces.ts` with a local Engine and Docker
to exercise the generated migration, workspace policies, HTTP routes, audit and cache.
PostgreSQL migrations retain authority over physical column names.
Repository plans use authored column names by default. Set `snake_case_columns: true` when
your DDL uses the pack's snake-case naming variant. For example, `schemeId` then resolves
to `scheme_id` in SQL. Query parameters, result aliases, and HTTP names retain their
authored spelling.

`ApiError.payload` holds the `DeclaredFailure` that carries it, so the error body's payload is typed.

## PostgreSQL temporal reads

With `repositories: true`, a projected scalar `instant` uses its source property's precision,
including aliases and fields inside related records. The repository converts the PostgreSQL
offset to UTC and truncates excess fractional digits before caching the result or decoding
the response. For example, `2025-01-01T03:30:00.777948+03:30` becomes one of these values.

| Authored precision | Public value                  |
| ------------------ | ----------------------------- |
| `second`           | `2025-01-01T00:00:00Z`        |
| `millisecond`      | `2025-01-01T00:00:00.777Z`    |
| `microsecond`      | `2025-01-01T00:00:00.777948Z` |

Missing fractional digits are zero-padded. Nulls stay null. Dates retain their calendar
value and ordinary strings pass through unchanged. An unrepresentable instant fails the
read. Shared Rust types still require the exact public format on input.

Ordering, equality and keyset cursors use the original database values. Two rows that
display the same millisecond can therefore appear in distinct microsecond order. Send
the returned cursor unchanged to continue. Repository execution supports `instant` and
`date` as scalar temporal kinds. Temporal arrays require a separate storage mapping.

By default each uncached request reads the current rows. A cursor still works after deletion of the
boundary row. If a row changes sort position between requests, it can appear twice or
be skipped. Use immutable order keys for stable traversal. If the entire result must
reflect a single point in time, query a fixed snapshot through a custom implementation.

To reject continuations when the data changes, install a `PageRevision` with
`DatabaseService::with_page_revision`. Its method reads a durable dataset version
from the page transaction after authorization. Advance that version in the same
transaction as every relevant write, including changes to related rows. Do not
reuse versions. The cursor and cache both bind this value. Restart from page one
after a stale cursor error. This mode cannot retrieve an earlier snapshot.

With the [contributor setup](../../../../CONTRIBUTING.md#standards-and-procedures), Cargo
and Docker, run `bun run dev:engine` in one terminal. In another, run
`bun source/sdk/tests/integration/axum-temporal.ts` from the repository root. Set
`DRYV_API_URL` if the local Engine uses a different port. The fixture compiles Python,
generates the shared Rust types, server, client and migration, and checks HTTP pagination
on disposable PostgreSQL databases across precision and page-size changes.

## Security

Generated models print `[redacted]` for fields marked sensitive. This affects `Debug` only. Do not log request bodies or callback URLs.

A router with an operation that requires authentication, a policy or a rate limit takes an
`Arc<dyn security::Guard>`. The application implements the guard. A failed check prevents dispatch.

1. Check cookie origins and restrict credentials to the accepted proofs. Call `authenticate`
   when the operation requires a caller.
2. Resolve each trusted rate key through `trusted` and pass the plain text value to `limit`.
   Supply a verified source such as the peer established by the server. Never trust a forwarding
   header from a client. Missing or blank values refuse the request.
3. Call `authorize` for each policy group. At least one alternative in every group must allow access.
4. Extract the request and call `limit` for each input key before executing the operation.
   The value is a JSON scalar. Decode a string with `serde_json::from_str::<String>(value)`
   and normalize it the same way the application does for lookup. A rejected trusted key or
   a malformed request never reaches this step.

### Migrating repository policies to 0.1.24

Each `policies::PolicyEvaluator` method now accepts a `PolicyRequest<'_>`. Its
`caller` comes from authentication. Its `target` identifies the operation and
carries only validated, non-sensitive, top-level scalar path fields. A sensitive
field stays out even when explicitly exposed in a URL. Query, header, cookie and
body values stay out as well. Operations without eligible fields have an empty
variant. Deny an unexpected operation or missing selector.

For example, a membership lookup for a workspace read can start like this.
The application's `active_membership` checks both IDs and excludes revoked rows.

```rust
async fn organization_current_workspace(
    &self,
    request: PolicyRequest<'_>,
) -> Result<OrganizationCurrentWorkspaceContext, ApiError> {
    let caller = request.caller.ok_or_else(ApiError::denied)?;
    let PolicyTarget::OrganizationGetOrganization { id } = request.target else {
        return Err(ApiError::denied());
    };
    let member = active_membership(request.transaction, &caller.subject, id).await?;
    Ok(OrganizationCurrentWorkspaceContext {
        organization_id: member.organization_id,
    })
}
```

A path ID selects a record. It never establishes membership or the caller's role.
Return trusted scope from the verified row. The generated SQL still applies both
the operation selector and the independently verified scope. Check any additional
body selectors in the operation's own checks or handler. Nested transaction steps
inherit the outer policy context and apply their own SQL scope.

Use the supplied transaction for membership checks. A separate connection can
observe different data. When revocation must wait for a protected operation,
lock the matching membership row with `FOR SHARE` until commit. The workspace
fixture demonstrates this. The cache lock comes before the first membership query.
Keep evaluators short and free of side effects. Each attempt rechecks access,
including cache hits, saved replay answers and retries after a competing claim.

The HTTP guard still runs before extraction. Only defer a target-dependent check
when the route uses the generated repository with that policy. A handwritten
service must enforce its own target checks.

### Migrating authenticated services to 0.1.23

Authenticated custom HTTP methods now take a required `security::Caller` after any replay key
and before the authored inputs. Use that value to identify the requester. A field named
`caller` remains an ordinary, untrusted input. The router discards preexisting caller
extensions and rejects missing or blank identities. Anonymous methods keep their existing
arguments. Repository methods still take `Option<Caller>` and job submission still binds the
verified submitter.

In `Guard::authenticate`, replace `Caller { subject }` literals with `Caller::new(subject)`.
For a verified session, return `Caller::for_session(subject, record_id)` instead. Use only a
server-side record identifier. Never pass a cookie, bearer token or client-supplied session ID.
The session reference is omitted from debug output and audit entries. The host must verify
session ownership, expiry and revocation. For example, a sign-out service can require the
current session before revoking it.

```rust
async fn sign_out(&self, verified: Caller) -> Result<(), ApiError> {
    let id = verified.session_ref().ok_or_else(ApiError::denied)?;
    self.sessions.revoke(&verified.subject, id).await
}
```

### Rate limits

Count atomically across all application instances. Separate counters by operation, key source,
key name, window and normalized value. When refusing a request, use the counter's clock to
compute the remaining whole seconds, rounded up. For an authored `RateLimited` failure mapped
to HTTP 429, use the following guard code.

```rust
security::retry_after(request, remaining_seconds)?;
return Err(DeclaredFailure::AppRateLimited.into());
```

The router emits `Retry-After` only on 429 and only when the guard supplies a delay.
It uses the longest supplied delay for this request, with a minimum of one second.
The JSON error body stays unchanged. Run `bun source/sdk/tests/integration/axum-live.ts`
to exercise both limit stages and cookie checks with a test guard and a controlled clock.

With application services, implement `Guard::authorize_record` for every record binding.
The router passes the policy, trusted source, target schema, field and relation path.
The default rejects access. Every ordinary binding must pass. At least one alternative
must pass if the operation declares alternative owners. A forbidden alternative lets
the router try the next owner. Other errors stop the request. Recheck ownership in
the SQL statement that reads or writes the record to prevent races.

With `repositories: true`, the generated SQL enforces scope in the database, including
related records and alternative owners. An inaccessible row is treated as missing.

### Audit

A router with an audited HTTP operation requires a guard and a final
`Arc<dyn audit::AuditSink>` argument. Even a public audited route uses this form.
The sink receives exactly five fields. The router supplies the operation ID, start
time in Unix seconds, verified actor when available, outcome and a fresh UUID.
A failed sign-in has no actor. Requests never provide their own audit IDs.
Guards must use stable, opaque subjects and keep credentials out of the subject.

Implement both methods in a durable store. `reserve` inserts a pending entry before
dispatch. Failure prevents the action. `complete` sets the outcome for that ID after
admission, extraction and execution, including cache hits and rejected requests.
A completion failure returns a generic server error. An operation may already have
committed. Reconcile pending entries after interruption before retrying effects.
The sink has no access through this interface to headers, paths, inputs, results or
error text. The host owns any audit for calls outside the generated HTTP router.
Audited jobs, relays and streams need dedicated adapters. The general warning remains.

### Repository read cache

For a feature using cache or invalidation, select `repositories: true`, install
`persistence::CACHE_TABLE` once in the same database, and pass the generated
`Arc<DatabaseService<P>>` to its router. The table contains serialized results.
Restrict it to the application and protect it like the source data. A missing
table refuses affected operations. A handwritten route cannot silently satisfy a
declared cache or invalidation rule. Unbound operations need a separate adapter.

Every lookup rechecks the HTTP guard, repository policies, inputs and trusted
ownership bindings. The key covers the generated plan, input, verified caller and
all trusted policy values. Without a caller, a private read runs uncached. Only
an explicitly shared public read may omit identity from its cache key.
The cache only stores successful results. It checks expiry on every lookup,
removes expired entries on fill, and retains at most 512 entries of up to 512 KiB
each. It evicts entries closest to expiry first.

Writes clear every projected affected read in their transaction, across all callers
and scopes. A failed write rolls back both changes. Use this repository for all
writes, including ownership changes. An external writer must take the same lock
before its first query and invalidate affected entries before committing.
Clear the table when changing external policy semantics or restoring data.
The implementation takes a PostgreSQL `SHARE ROW EXCLUSIVE` lock on the cache
table before acquiring a transaction snapshot, serializing cache operations and
invalidations across processes. Measure contention before choosing this cache
for busy workloads. The general warning remains for other configurations.

Run `bun source/sdk/tests/integration/axum-workspaces.ts` with a local Engine,
Docker and Rust. The proof checks audit isolation, policy refusal, missing storage,
caller and tenant switches, input changes, expiry, capacity and concurrent writes.

### Replay protection

For generated repositories, install the SQL in `persistence::REPLAY_TABLE` once in the same
database as your writes. Restrict access to this table because it contains complete answers.
Schedule deletion of rows whose `expires_at` has passed. A second request can reuse an expired
key even before cleanup runs.

The router takes client keys from a single `Idempotency-Key` header. A field key comes from
the decoded input. For caller boundaries supply a stable `Caller.subject`. Tenant values come
from the required policy. Missing identities stop the request. Policy checks run on every attempt.
The service hashes the operation, identity and key, compares a digest of input and trusted
context, and returns 409 on a mismatch. A successful answer and the database mutation commit
in one transaction. A rollback removes the reservation. This guarantee covers database effects
in that transaction only.

Handwritten services receive the client key and must implement replay themselves. The pack
continues to warn because it cannot guarantee their behavior. Run
`bun source/sdk/tests/integration/axum-replay.ts` from the repository root with Cargo and Docker
available to check concurrent retries, conflicts, expiry, interruption and ownership.

## Transactions

A transaction query runs all its steps in one database transaction, at repeatable read unless it
asks for serializable. Each step applies its own record scope; a step that finds no record the
caller may reach rolls everything back. Savepoints are not supported.

## Events

Generated repositories raise the events of an operation and of its transaction steps to the
publisher given to `DatabaseService::with_events`, only after the commit. An operation that raises
events refuses to run without one, and one whose declared payload has no binding rolls back. The
publisher runs or forwards the reactions.

- `at-most-once` events are offered once.
- `at-least-once` events are saved in the same transaction and removed once the publisher succeeds.
  Install the SQL in `persistence::EVENT_TABLE` and call `DatabaseService::deliver_pending`
  repeatedly to retry. Reactions must tolerate duplicates.

Handwritten services raise their own events, so the pack warns for them.

## Live subscriptions

For each event with a `live` facet, the pack generates a GET route at the declared path. Merge
`live::build_live_router(Arc::new(feed))` into your Axum router. Implement `security::Guard` and
`live::Live` on the feed. Each subscription supplies a fresh stream of typed occurrences from
your publisher. Each scope method returns a trusted value from the named policy for the current
caller. Return an error if the value is unavailable. Empty text is refused.

The router checks the caller and every policy group before opening the stream and again for
each occurrence. It closes the stream on a refusal, identity change, lost trusted context or
source error. An unrelated occurrence is skipped. It must match all required bindings and,
when present, one alternative binding from a granted policy. Missing and null fields never
match. An event with `across: true` skips only the payload comparisons.

The response is a server-sent event stream. Each `data` field contains the JSON payload, or
`null` for an event without a payload. The source must supply new occurrences only. There is
no replay on reconnect. This subscription is separate from retries to the publisher.

Run `bun source/sdk/tests/integration/axum-live.ts` from a prepared checkout with Cargo to
generate and compile an example and exercise the Axum router in memory.

## Relaying operations

Activate the pack under the gateway application with `operations: provided`. For each named
relay, call the generated `relay::<group>_<operation>` function from your gateway adapter.
For example, a gateway forwarding `worker.Submit` calls
`relay::worker_submit(&gateway, &provider, request_parts, draft).await`. A relay never mounts
the provider's local route or infers a public path.

- Implement `Gateway` to authenticate the caller and resolve a tenant and target from trusted
  session data. Check every relay policy against the typed call. Never trust identity, target
  or approval headers.
- Bind `Provider` to a configured application. Independently verify the session and target,
  enforce scope and limits, and check every provider policy group. The generated function
  refuses a changed caller, tenant, target or provider. Only the typed input, identities and
  authored route metadata are visible to the provider.
- When approval is required, the provider must atomically consume an unexpired decision
  bound to the identities, operation and declared input paths before execution. The gateway
  has no way to grant approval. The provider owns the decision store and transport. Keep
  verification, approval consumption and execution together at the provider. Use
  `call.route().approval_ttl_seconds` as the maximum age from the trusted grant time.
  It takes the shorter of the relay and operation limits when both exist.

A provider's separate HTTP route returns 403 for an operation requiring approval because
the ordinary Axum handler has no approval store. Use the checked provider adapter for those
operations. The pack deliberately leaves its general approval warning enabled.

Run `bun source/sdk/tests/integration/axum-relay.ts` to generate a two-application fixture and
exercise its denial cases. The fixture uses an in-process provider and a single stored decision.

## Background jobs

Open `jobs::Jobs::open(directory)` once at startup. Pass the shared `Arc<Jobs>` after the
guard to each generated router that accepts jobs. An authorized HTTP submission receives
`202 Accepted` and `{ "job": "<id>" }` only after the queued input is on disk. The submission
handler never invokes the operation synchronously. Use the queue's `run_next` in a trusted
worker. The worker receives the typed input and a `Work` handle. It must check current
permissions before performing side effects.

```rust
jobs.tasks_export_files.run_next(|work, input| async move {
    authorize_export(work.submitter()).await?;
    if work.cancelled().await? {
        return Err(ApiError::denied());
    }
    work.progress(0, Some(1)).await?;
    export(input).await
}).await?;
```

Pass `Submitter::account(&caller)?` from a verified session to `inspect`, `result` and
`cancel`. A job ID alone grants no access. The same text used as a system identity is a
different submitter. Application code supplies its own inspection endpoints.

Progress exposes counts only. Cancellation stops queued work immediately. A running worker
checks `cancelled()` cooperatively. A successful side effect stays successful even if a
cancellation request arrived concurrently. The queue keeps terminal outcomes, resumes
queued items on restart and marks previously running work interrupted for manual review.
Jobs requiring approval, replay protection, cookie changes or completion headers are
refused on ordinary HTTP submission. The submission response only acknowledges the job.

This implementation uses a local, exclusively locked directory and Rust 1.89 or newer.
Supply a private directory on a durable filesystem supporting file locks and atomic rename.
Queued inputs and completed results are stored there in plain text. Each mutation rewrites
one operation's snapshot. Budget disk space for retained outcomes. The queue is intended
for one process and a bounded workload. Run `bun source/sdk/tests/integration/axum-jobs.ts`
to exercise HTTP admission and recovery across a worker process exit.

### Scheduled background jobs

The application calls each generated `schedule_*` method from its own timer. No HTTP
trigger is generated for a schedule. Pass a stable deployment start and the current
time in Unix seconds from trusted application state.

```rust
let tick = Tick { enabled_at: deployment_start, now: clock.now_seconds() };
let queued: Option<JobId> = jobs.schedule_tasks_reconcile(&guard, tick, input).await?;
```

Implement `ScheduleGuard::system` to authenticate the configured system identity for
the operation. In `authorize`, check each policy against that identity and permit crossing
owners only for the exact schemas listed in `schedule.across`. Empty means no crossing.
Every group must pass. A refusal can try the next alternative. A guard error aborts the
tick. The worker must check current permissions again before applying the typed input.

- Daily runs use the declared local time and the host's IANA zone database. Missing
  zone data refuses a tick. A repeated local time uses the earlier occurrence. A skipped
  time shifts forward by the gap.
- Intervals start after one full elapsed interval and stay aligned to `enabled_at`.
  Keep this value stable across restarts.
- A delayed tick queues only the latest due occurrence. The queue records its time in
  the same durable write as the job. Duplicate and older ticks return `None`. A failed or
  interrupted job still occupies its occurrence and requires separate recovery.

The pack keeps the general schedules warning. It supplies a host adapter only for local
background jobs without approval, replay or rate limits. The host owns timer delivery,
work execution, and any domain-specific catch-up or retention decisions.

## Durable workflows

Activate the pack for one application and list the workflow roots in that application's
`execution.workflows`. Each selected root gets a module such as `workflows::demo_publish`
with typed `Input`, `Command`, `Definition` and `Run`. The host supplies an implementation
of `Host<Definition>` and drives the workflow. There is no public trigger.

```rust
Run::start(&host, &caller, run_id, input).await?;
let state = Run::resume(&host, &caller, run_id).await?;
// On a trusted event, persist the match before resuming under the original caller.
if Run::deliver(&host, &sender, message).await? {
    Run::resume(&host, &caller, run_id).await?;
}
```

The adapter supports a single linear chain of synchronous calls and one timed wait.
Use `flow.call(reserve, undo=release)` and match every required field on the event
against a whole text, boolean or integer workflow input. A subsequent call can receive
the verified event with `.input(publish.input, approval.payload())`. Arguments bind in
target order. Return values, nested paths, step-output bindings, conditional edges,
forks and nested workflows require a custom adapter. Unsupported shapes fail compilation
or refuse to start. An event match cannot satisfy a separate operation approval rule.
Operations with approval, replay, transaction, audit, rate limit, retry, timeout, job or
cache requirements need a dedicated adapter.

The host must provide these guarantees.

- Authenticate the caller and authorize each control action. Verify the sender and the
  entire event envelope, including run, event, plan, delivery ID and payload. Every
  operation and undo runs through the application's protected dispatcher. Check current
  policies, input validity and record scope. Use the complete invocation key for deduplication.
- Store private typed checkpoints in the application's declared execution store. Key them
  by workflow and run. Create only when absent, then atomically compare the previous
  revision on each durable write. Fail on conflicts. Keep run IDs unique and never reuse
  them after deletion. The adapter rejects a changed plan, caller or starting input.
- Supply trusted time in Unix seconds and resume waiting runs to process expired deadlines.
  The timeout boundary is exclusive for delivery. Call `Run::cancel` as the original caller
  to apply the declared cancellation behavior.

Return `Effect::Rejected` only when an action had no effect. With compensation enabled,
failure, timeout or cancellation undoes completed calls newest first. A missing or failed
undo parks the run. The adapter writes `Parked` before each protected dispatch. If the
worker dies or the outcome is uncertain, call `Run::reconcile` as the original owner.
It checks authorization again and asks the host for the exact command and attempt's
outcome. Return `Resolution::Applied` only with a matching durable receipt. Return
`Resolution::Fenced` only when the provider guarantees that the attempt never applied
and can never complete. Missing evidence leaves the run parked. Reconciliation does
no dispatch. Call `Run::resume` separately to continue or retry a fenced attempt.

Run `bun source/sdk/tests/integration/axum-workflow.ts` for a generated two-process proof
with a fixture-owned file store. It checks release and digest correlation, actor isolation,
restart after a matched review, rollback, cancellation, timeout and uncertain effects.

## Ranked repository reads

A full-text read matches all words using the PostgreSQL simple configuration. Quotes
and punctuation are text input. A blank search browses eligible records. The repository
uses a fixed-point relevance score, a requested sort when present, then the remaining
order and primary key. Changing the caller or search criteria invalidates the cursor.
Totals and facet buckets use the same snapshot and filters as the hits, before paging.
The repository binds constant equality filters even when no request parameter is present.
It refuses reads with unevaluated expression rules. Implement those in a dedicated adapter.
The pack also supports configurations without generated repositories, so the planner
still warns about full-text support.

Run `bun source/sdk/tests/integration/axum-search.ts` with a local Engine, Docker and
Rust. It checks two accounts, hidden records, filters, Unicode, seven sort choices, ties
and permission changes. The disposable database receives 20,000 additional rows. The
runner reports local HTTP timings and the query plan for the matching predicate.

## Caller-chosen sort, search and select

A read whose plan has `dynamic` lets the caller shape the response. `sort` takes `field` or `-field` and leads the read's order; `search` keeps rows where any listed text field contains the text, ignoring case; `select` is a list of field names that limits the members of each row. A name outside the listed fields is a validation error, and a missing input leaves the read as declared.

## Shared HTTP types

Bind `schema.types`, `property.types` and `property.enum.types` to one `unit/types/rust` activation with `http: true`. Set `types_crate` and `types_dependency` to its Cargo package and dependency value. A standalone consumer owns its definitions when these inputs are absent. Group modules expose types and contain one module per feature. Complete JSON inputs reuse their serializer. A path field, query parameter or alternate representation requires separate binding.

Request components, response models and upload representations reuse the shared types.

Jobs, workflows, live events, relays and uploads select their runtime support. PostgreSQL support requires `repositories: true`. Only operations with persistence plans emit plan files. The schedule dependency follows the jobs module.

## Typed execution extensions

Enable repositories and set **production** on the activation to turn missing HTTP execution bindings and unsupported security requirements into planning errors. Give each extension one entry in **implementations** with an operation reference and a role. See the [mixed example](../../../../source/sdk/tests/fixtures/projects/axum-mixed/dryv.yaml).

- A **provider** runs a typed check in the authorized transaction before the generated read or write. A failure aborts that transaction.
- A **query** supplies the typed result for an ordinary read. The adapter owns the SQL and must honor the read contract. Use generated execution for scoped or cached reads.
- A **service** supplies the typed result for an operation without a generated read or write.
- Leave an ordinary generated operation unbound.

Implement the feature’s Extensions trait outside the generated destination and pass it to DatabaseService with **with_extensions**. The contract requires schema inputs and non-streaming results. Each adapter gets the transaction, authenticated caller when present and policy values. The caller cannot supply those values through input fields. The generated wrapper decodes the result before commit. Code with database access remains trusted.

The [mixed fixture](../../../../source/sdk/tests/integration/axum-mixed.ts) uses a separate worker crate with generated SeaORM table and column symbols. It runs the same bounded query on a connection and on a service transaction. Keep authorization in the caller when using that crate independently. Declare mandatory decisions in operation access. Reference policy context in mutation assignments for trusted values. The generated evaluator runs in the database transaction before replay and cache lookup. An optional provider extension runs only on fresh execution and cannot replace these policies.

A production activation lists each externally evaluated policy once in `policy_providers`, using its policy reference. The planner rejects missing, duplicate and unused providers. Removing a supplemental operation adapter leaves the authored access requirements intact. The evaluator must implement the generated trait, including the typed context returned by each policy. A generated plan that needs an adapter cannot run through the plain `execute` entry point.

## Responses by outcome

For a scalar union with a distinct HTTP status per member, bind the shared Rust types pack. Axum matches the service result and sends the selected JSON payload or an empty body. Only the selected member supplies response headers. Redirects send `Cache-Control: no-store`. This dispatch does not support cookie changes, exclusions, file bodies, streams, entity tags or alternate media. The [outcomes fixture](../../../../source/sdk/tests/fixtures/projects/axum-outcomes) exercises the service, raw HTTP and generated Rust client.

## Continuations

Ordering tuples retain database precision. The server authenticates each tuple together with the operation, plan, caller, policy values and effective filters. Changing page size is allowed within the declared bounds. Out-of-range limits and offsets are rejected. Cursors expose ordering values and must be treated as opaque by clients. A process generates a random key on startup. Supply one stable random 32-byte secret with **with_cursor_key** for multiple replicas or restart continuity. Rotation invalidates prior continuations and partitions cached pages. Each page uses a fresh transaction. A row that changes its ordering key can cross the cursor and be missed or seen again.

### Related values

A read can select counts, existence and numeric aggregates over a direct relation. PostgreSQL applies the selection filter and groups direct counts, existence checks, sums, averages, minima and maxima by the full parent key. Each selection returns at most one row per parent key. Counts include matching children with null values. No matching children yield null for these aggregates, zero for count and false for existence. Minimum and maximum use the selected field’s temporal precision. Multi-hop numeric aggregates and grouped root reads require a backend with those capabilities.

## Custom list paging

An operation with its own `paging` declaration exposes an operation-specific size helper, such as `browse_page_limit(&input.limit)`. It returns the supplied size or the authored default, and returns `None` if both are absent. Out-of-range values fail with HTTP 422 before the service runs. Direct custom services can use the same helper. They own the source order, cursor validity and page boundaries. Generated reads continue to use the query plan.

## Repository route ownership

A router containing a generated repository operation requires a concrete
`Arc<DatabaseService<P, X>>`, including when caching is disabled. Supply typed
extensions with `with_extensions`. A replacement service could bypass the
repository's transaction and policy checks. Stream handlers retain their
record-scope checks at the transport boundary.

## Calling the repository from another process

Set `repositories: true` and depend on the generated crate with Cargo
`default-features = false` for a worker using the repository service traits.
The default `http` feature supplies the Axum adapter. Use the same policy
evaluator and caller identity on every path. The worker profile covers typed
database operations without HTTP-only ports, file uploads or server middleware.

An uncached provider can check a request, or implement a private synchronous
transaction participant with a named input and result. Bind the calling
operation with `role: provider`, implement its generated extension trait,
and pass it to `with_extensions`. Participants use the parent transaction.
Keep external delivery outside it. A rollback cannot undo a provider call.
The mixed fixture uses persisted state, separate receipts and fenced recovery.

A result adapter cannot take over a paged, scoped or cached read. For full-text
queries use `with_search_ranking` to select a supported ranking function.
Generated code owns predicates, facet counts, ordering, limits and continuation
validation. Reauthorize each call. A cursor binds the caller, session, policy
grants, owner slots, resolved filters, ranking and optional dataset revision.
Reissue old cursors after upgrading the format. Unused trusted clock values
do not invalidate a traversal. A time used as a filter must be stable or the
client must restart. A revision source must read the transaction snapshot
and advance atomically on every relevant change. Historical reads require a
separate retained data source.

The `axum-search` PostgreSQL example materializes multiple sources into
one search projection. A writer commits changes to visibility, rank or
membership with the revision increment. Read the revision through the
supplied transaction. An old continuation returns a validation issue asking
the caller to restart. Reevaluate access on every call. Only stable scope
bindings participate in cursor authority. All trusted values partition
cached answers, including transient values. The example uses a changing
policy clock with no time cutoff in the search predicate. Time-dependent
predicates that need stable results require their own fixed cutoff or
revision policy. A revision cannot recover past records.

Transaction bindings preserve sensitivity through nested fields. Extracting
a child of a sensitive provider result still requires a sensitive destination.
Verify every external transfer independently. The mixed fixture attempts
redemption through the public client after delivery failure, lost acknowledgement,
recovery and expiration. Receipts and fenced state changes protect this one
simulated effect. A live subscription has no durable replay guarantee.


## Scoped ranking

Bind an implementation with `role: rank` for a bounded, ordered list. The generated reader enforces policy, record scope, projection, order and the candidate limit in PostgreSQL. The feature extension receives the projected candidates and any declared input. It returns one signed integer score per candidate, with larger scores first. A tie preserves the database order. Include a unique tie-breaker in that order. A different number of scores fails the call. The extension receives no transaction handle and cannot add rows or replace projected fields.

The candidate bound applies **before** ranking. Use this for ranking a known shortlist. Global ranking, continuation across shortlists, dynamic ordering, envelopes and cached ranking require another execution contract. The separate `query` adapter supplies complete flat results and cannot claim database-enforced authorization for a scoped read.


### Repeated query fields and batch writes

The server and Rust HTTP client use form encoding for query strings. A list uses repeated names in input order, including repeated values. A scalar with two supplied values is invalid. Optional text distinguishes absence from an empty string. Strict inputs reject extra query fields and use the wire names declared on the bindings. The generated executor applies the authored list bounds, including on direct calls.

A bounded list of keys selecting one primary-key column drives a single update or delete transaction. The executor checks each key under the same policy context and orders the keys before locking. Duplicate keys are invalid. A missing key raises the declared failure and rolls back earlier changes. Use a distinct operation for replacing a collection.
