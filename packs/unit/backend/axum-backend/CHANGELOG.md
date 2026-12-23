# Changelog

## Unreleased

- Parse strong If-Match headers into the declared revision type, including shared properties.

- Require the generated database service on all repository routes.
- Bind keyset pages to an optional dataset revision and expose the effective relay approval lifetime.
- Reconcile interrupted workflow calls and compensation using provider receipts or fenced attempts.

- Redact sensitive fields when formatting generated models with Rust `Debug`. Serialization and request handling are unchanged.

- Evaluate the `null`, `empty` and `text` (contains, starts-with, ends-with) rule nodes in persistence checks.
- Fail generation with a named message when a schedule asks for overlap skip/allow, missed skip/catch-up, a skipped-gap skip or a repeated second/both. The backend runs the latest due occurrence once, queued behind earlier work.
- Not consumed: retry growth, ceiling and deadline, stream limits, WebSocket inputs and recheck, and the operation `cost` hint. This pack renders none of those concepts.

## 0.1.26

- Declare `read-paging`, `read-bound`, `list-filters` and `dynamic-reads`. A read of many rows with no page, keyset or page number is cut at its `most`.
- Not declared, so planning warns for each operation that needs them: `query-conditions`, `query-aggregates`, `query-grouping`, `operation-paging` and `owner-assignment`.

## 0.1.25

- Consume the ordered list of HTTP cookie bindings. Raw IR must use a list even for one binding.
- Append every present value as a separate secure, HTTP-only cookie. If a value is unsafe, send no cookies and return an error.

## 0.1.24

- Breaking change for repository hosts. Each `PolicyEvaluator` method now receives a `PolicyRequest` with the verified caller, typed operation and non-sensitive path fields, and the active transaction.
- Validate the input before policy evaluation. Check trusted ownership values before cache and replay lookups, and evaluate policies again if replay reservation restarts the transaction.

## 0.1.23

- Breaking change for Rust hosts. Authenticated custom HTTP service methods now receive the verified `Caller` before authored inputs, following any replay key. Anonymous, repository and queued job signatures stay the same.
- Replace `Caller { subject }` literals with `Caller::new(subject)` or `Caller::for_session(subject, record_id)?` to supply a verified, server-side session reference.

## 0.1.22

- Send fixed and output-derived response headers, including redirects with no response body. Reject invalid headers before returning cookies.
- Read cookie values and omit excluded fields directly on the typed service result.

## 0.1.21

- Refuse blank trusted rate keys and multiple Origin headers on cookie mutations that require an origin check.
- Let a guard set a request-specific `Retry-After` delay on a 429 from either a trusted key or a parsed input key.

## 0.1.20

- Audited HTTP routes require a sink for five metadata fields, including a verified actor when available and a generated request ID.
- Cache repository reads per caller, verified scope and input. Share only explicit public reads. Commit invalidations with writes in the same database.

## 0.1.19

- Bind fixed read filters, refuse unevaluated expression rules and calculate ranked hits, total and facets from the same scoped rows before keyset paging.

## 0.1.18

- Generate a typed host adapter for selected sequential workflows with one correlated wait. Persist the matched event, undo completed calls in reverse order and park uncertain effects.

## 0.1.17

- Scheduled background jobs take a trusted host tick and a system guard. Queue the latest due daily or elapsed occurrence once, even across concurrent ticks and process restarts.

## 0.1.16

- Queue typed background jobs durably, return a handle with HTTP 202, and restrict inspection, results and cancellation to the submitting identity. On restart, resume queued work and mark abandoned running work interrupted.

## 0.1.15

- Generate typed entry points for named application relays. Check the gateway and provider independently, require the same caller, tenant and target, and preserve the provider's approval requirement. Relays never register a local HTTP handler.

## 0.1.14

- Decode typed file uploads from multipart fields or a bytes body. Check required and repeated parts, declared media types and file sizes before calling the service.

## 0.1.13

- Generate typed server-sent event routes for live events. Check sign-in, policy groups and trusted scope before subscribing and before each delivery. The application supplies the live source and policy values.

## 0.1.12

- Repository operations raise their events (`capabilities.security: event-delivery`). `EventPublisher::publish` now returns a result. `at-least-once` events are kept in `persistence::EVENT_TABLE` and retried by `DatabaseService::deliver_pending`.

## 0.1.11

- Repository operations run transaction steps in one database transaction, each under its own record scope; any failure rolls all of them back. Events are published to `DatabaseService::with_events` after the commit. Savepoints are not supported and refuse the request.

## 0.1.10

- Repository reads page by keyset in any declared order with an opaque cursor; a cursor from another request is refused.
- Repository reads and writes skip records marked deleted (`capabilities.security: soft-delete`).
- Repository writes answer the failure a unique rule names (`capabilities.security: unique-rules`).
- A read parameter that matches empty records when not sent (`capabilities.security: query-absent-empty`), or that is required, is enforced.
- Operations carry a list of rate limits, each with its own key (`capabilities.security: rate-limit-keys`), and all of them must pass. `Requirements.rate_limits` replaces `rate_limit`. `Guard` gains `trusted`, and `limit` receives the key value. An unknown trusted key refuses the request.

## 0.1.9

- Generated repositories apply caller or tenant replay protection to database writes. Install the replay table before using this option. Operations using a client key now receive it as a service argument.

## 0.1.8

- Repository mode enforces scopes with alternative owners and scopes reached through a relation (`capabilities.security: record-scope-alternatives, record-scope-relation`). Another owner's record answers the operation's missing-record failure, and a create under another owner's parent is refused.
- Repository operations no longer answer 500 when a field or assignment has no default or literal value.

## 0.1.7

- A scope with alternative owners, or one reached through a relation, is not implemented and refuses the request.
- Policies are entries that all must pass, each passing when one of its policies does (`capabilities.security: policy-groups`). `Requirements.policies` is now a slice of slices.

## 0.1.6

- Routers enforce `authentication`, `policies` and `rate-limit` through a `Guard` the application implements. A router with a guarded operation takes it as a second argument.
- `persistence::Caller` is now `security::Caller`, re-exported.

## 0.1.5

- Inputs that bind several fields to the body send and read one JSON object, with array and nullable field types.

## 0.1.4

- `ApiError.payload` holds the typed `DeclaredFailure` instead of untyped JSON.

## 0.1.3

- Records with primitive values are typed maps instead of untyped JSON.

## 0.1.2

- Routers give declared failures the HTTP status their operation maps, with and without repositories.

## 0.1.0

- Initial Axum backend package with serde models, semantic service traits and HTTP routers.
