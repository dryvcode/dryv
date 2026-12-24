# Operations

## Meaning

An Operation is a named executable semantic capability of the authored software.

Operation identity exists independently of transport. HTTP, schedules, WebSocket reachability, and future callable transports are owned mappings around the Operation rather than root declarations.

## Canonical shape

An Operation may define:

- required `group` and an optional `feature` of that Group;
- optional semantic `role`;
- one `input`: named `fields`, or one `schema`;
- one `output`;
- declared failures;
- emitted Events;
- access/policy requirements;
- execution semantics;
- Operation-owned facets (`http`, `websocket`, `rpc`, `schedule`), one per kind;
- universal semantic metadata.

### Roles

The canonical optional role vocabulary is:

```text
create
update
delete
detail
list
search
validate
transform
action
```

A role describes semantic intent. It does not select a framework controller, ORM operation, route, transport, or implementation strategy.

When an operation directly references a projected Schema, Runtime validation checks that the projection purpose matches the role and direction:

| Operation role | Input projection purpose | Output projection purpose |
| -------------- | ------------------------ | ------------------------- |
| `create`       | `create`                 | `read`                    |
| `update`       | `edit`                   | `read`                    |
| `delete`       | `query`                  | `read`                    |
| `detail`       | `query`                  | `read`                    |
| `list`         | `query`                  | `read`                    |
| `search`       | `query`                  | `read`                    |

`custom` is compatible in either direction as an explicit exception. `validate`, `transform` and `action` impose no projection-purpose constraint. Ordinary non-projected Schemas remain valid for every role; roles do not cause hidden projection derivation. Validation applies to a whole-schema input, each named schema-valued input field and a schema-valued output. Nested Schemas inside a wrapper are validated through their own declarations rather than recursively assigned an Operation role.

Operations and queries also accept the cost role words `cheap` and `costly` in `roles`. A concept is one or the other, and a child's cost replaces its base's. Packs may use them; the Engine does not act on them.

An incompatible direct reference produces `ir.operation.projection_purpose_incompatible` at the input or output reference. Authors and compilers preserve the explicit role and projection purpose; the Engine owns this compatibility decision.

## Bases

An operation has at most one parent, written `extends`, and `abstract: true` marks a base; a base may belong to a different group than its child. `access.authenticated` may be left unset (null) so a base decides it: the closest operation that states it wins, and a child that states `false` overrides a base's `true`.

```yaml
operations:
  Reading:
    group: { $ref: "#/groups/docs" }
    abstract: true
    tags: [audited]
    access:
      authenticated: true
  ReadDraft:
    group: { $ref: "#/groups/docs" }
    extends: { $ref: "#/operations/Reading" }
    input: { schema: { $ref: "#/schemas/DraftId" } }
    output: { $ref: "#/schemas/Draft" }
```

Only an abstract operation is a parent; a concrete operation is a leaf. A base carries policies, failures, events, execution settings, tags, roles and notes, and no input, output, query, mutation, effects or facet (`ir.operation.base_body`). The Engine checks cycles (`ir.operation.inheritance_cycle`), that the parent exists (`ir.operation.unresolved_parent`) and that it is abstract (`ir.operation.parent_concrete`), then resolves each concrete operation once: single settings take the closest value, and policies, failures, events, checks, rate limits, tags, roles and notes add up. An abstract operation has no route and is not generated or called.

Groups and features follow the same rule: `extends` names one abstract parent and `abstract: true` marks a base. A base group or feature owns no declarations (`ir.group.base_member`, `ir.feature.base_member`) and carries policies, facets, tags, roles and notes. In Python, `Group("docs", extends=base)`, `Group("base", abstract=True)` and `group.feature("Save", extends=mark)` write them.

## Input and output

An Operation takes **one input** and returns **one output**, like a component that takes one props object. Every value it receives has a name, so bindings and generated code use names, never positions.

The input is either named fields, in declaration order:

```yaml
input:
  fields:
    - name: userId
      value:
        $ref: "#/properties/primitives/shared.Id"
    - name: body
      value:
        $ref: "#/schemas/users.UpdateUserBody"
output:
  value:
    $ref: "#/schemas/users.User"
```

or one schema, whose fields are the input fields:

```yaml
input:
  schema:
    $ref: "#/schemas/users.UserListQuery"
```

Both are optional. Field names are unique, and values are `ValueRef`s (`PropertyRef | SchemaRef`). Operations don't own anonymous type expressions: richer meaning is modelled as Properties or Schemas first.

Templates always see named fields: for a schema input, `operation.input.fields` lists the schema's effective fields (inherited fields first, then local fields, in authored order), and `operation.input.value` is the schema itself.

## Port references

A reference to an Operation's output, or to one of its input fields:

```yaml
$ref: "#/operations/users.UpdateUser"
direction: input
field: userId
```

`field` names an input field. It is omitted for the output, and for the **whole input** when the input is one schema (for example, a list endpoint binding its query schema as a query object). Validation rejects unknown fields, whole-input references to an inline-fields input, and duplicate bindings. Required fields must all be bound; optional schema fields may be left out.

Do not use physical pointers such as `#/operations/users.CreateUser/input/fields/user`.

Workflows still bind by position. An operation step sees a schema input as position 0 and named fields in declaration order; the output is position 0.

## Named read bindings

An operation can declare `query` with a named query reference and a binding for
each parameter. Bindings identify a named operation input or a value provided
by an attached policy. A direct output references the root query-derived
schema, with `output.array` for a many-result query. A composed output maps each
field to rows or paging metadata. A zero-or-one query binds a declared
missing-result failure.

The Engine validates bindings and result shapes. Repository execution requires
an implementation or a generation pack that consumes the query contract.

## Atomic set mutations

Binding a **required array** to the single scalar primary key in a mutation selector requests one atomic update or delete. Declare both a positive minimum and a maximum array length. The property of each element must match the key. Use a declared missing failure. A batch cannot change its own key, use the selector array as a field assignment, return a single row or silently skip a missing key. Assigning an array to an array column still replaces that column.

The generated PostgreSQL and SQLite executors reject duplicate keys before applying any change, order keys consistently, and use one transaction. Every key must match a visible row. A missing or concealed row rolls back the batch. A successful batch raises each operation-level event once, subject to the target's delivery capabilities. Check for `batch-mutations` in backend security capabilities.

## Conditional mutations

An update or delete normally names a declared `missing` failure. A mutation with no returned row can instead set `on_missing: succeed`. The Python and TypeScript builders use `succeed_if_missing()` and `succeedIfMissing()`. A missing row and a stale selector then have the same successful result. This is appropriate for a removal that callers can repeat. Use a declared failure when callers must detect stale versions. An unmatched write raises no mutation event.

A create can set `on_conflict: ignore` for insert-if-absent or `on_conflict: update` to replace the explicitly assigned non-key values. Use `on_conflict("ignore")` in Python or `onConflict("ignore")` in TypeScript. The target is the entire stored primary key. Assign it explicitly. Other uniqueness constraints still require their declared failure mappings. Ignoring a conflict cannot promise a returned row. Conflict updates exclude automatic system fills and cannot change fixed, system or transition fields.

Record scope and soft deletion require separate authorization and lifecycle decisions. The Engine rejects these combinations with conflict actions. On PostgreSQL a concurrent insert can abort a repeatable-read snapshot. A standalone generated conflict action can restart twice after a serialization conflict. It rechecks policy in each new transaction. An operation with a custom extension or a surrounding transaction cannot restart an individual step.

## Failures and Events

Operations may declare reusable Failure references and emitted Event references:

```yaml
failures:
  - $ref: "#/failures/users.EmailTaken"
emits:
  - $ref: "#/events/users.UserCreated"
```

The Failure/Event definitions remain owned by their canonical registries.

An Operation emitting an Event and an Event declaring listeners are separate relationships:

```text
Operation -> emits -> Event
Event -> listeners -> Operation / Workflow
```

## Access and execution

Operation-owned semantic execution facets currently include:

- sync/async mode;
- timeout;
- rate limiting;
- cache TTL;
- transaction requirement;
- retry/backoff;
- idempotency;
- audit requirement;
- invalidation relationships.

An input field that is a secret is marked `sensitive`: on the schema field for a schema input, on
`input.fields[]` for inline fields (Python `Field(Password).sensitive()`, TypeScript
`.sensitiveInput("password")`). The HTTP facet rejects a sensitive value in the path or query unless
that binding says `exposed: true` (`query("token", exposed=True)`), as an emailed link must.

### Timeouts and retries

`timeout.seconds` is the time allowed for one attempt. `retry.max_attempts` counts the first
attempt, so 3 permits two retries and 1 disables retries. `backoff.seconds` is the delay
between attempts. There is no implicit timeout or retry policy. A feature overrides its group,
which overrides its parents and applications. An operation overrides them all. These choices
are resolved independently before emitting IR. Conflicting application defaults require an
explicit choice at a narrower scope.

Repeated attempts require a read without observable effects or [replay protection](#replay-protection).
A write, emitted event, cache invalidation or external effect rules out a plain read, even for
an operation marked `list`. With replay, use the same identity for every attempt. The delays
alone must fit inside the retention period. Stop retrying if the original replay window can
no longer be guaranteed. An elapsed timeout does not establish that a write rolled back.

`retry.growth` is `fixed` (every delay is `backoff`) or `exponential` (each delay doubles the one before it). `retry.ceiling` caps any one delay and cannot be shorter than `backoff`. `retry.deadline` says whether `timeout` bounds each `attempt` or the whole `call`, delays included, and needs a `timeout`. `growth` and `ceiling` need a `backoff`, and exponential growth needs at least three attempts. The delays checked against the replay window are the grown delays after the ceiling applies.

```yaml
execution:
  timeout: { seconds: 30 }
  retry:
    max_attempts: 5
    backoff: { seconds: 1 }
    growth: exponential
    ceiling: { seconds: 30 }
    deadline: call
```

### Background jobs

Use `operation.background()` in Python or TypeScript. Declare the operation output as the eventual result, then require authentication or supply a system schedule.

A durable job returns a handle immediately. The operation output is the eventual result. Only the verified identity that submitted the work may inspect the job, retrieve its result or cancel it. For a scheduled run the submitter is a trusted system identity. Clients cannot supply the identity to use for these checks.

```yaml
execution:
  mode: async
  job:
    inspect: submitter
    cancel: submitter
    recovery: resume-queued
    progress: units
```

Progress counts completed units with an optional total. Store queued work durably before acknowledging it. On restart resume queued work, mark abandoned running work interrupted, and preserve succeeded, failed and cancelled outcomes. Interrupted work requires review before another attempt. Never share a job handle through a response cache. The job consumes and produces finite values. An HTTP submission returns 202.

### One-time approval

Both authors take references to inputs. For example, Python uses `run.confirm(run.input.field(Arguments.command))` and TypeScript uses `run.confirm("command")`. Repeated calls add selections.

An approval covers the operation, the trusted caller, the target, the selected input values and a finite expiry. A decision for one target or caller cannot be reused for another, even when the inputs are identical.

```yaml
execution:
  approval:
    - { $ref: "#/operations/Run", direction: input, field: checkout }
    - { $ref: "#/operations/Run", direction: input, field: command }
```

`execution.expiry` is how long a decision stays valid and exists only with `approval`. The selection is an ordered list: reordering arguments is a different approval.

A selection names an input of this operation, optionally with a nested path. It must be available before execution. Include every argument that can change the approved action. The implementation must compare the values and atomically consume the unexpired decision before executing. Concurrent uses cannot both succeed. A refused or missing decision prevents execution. Approval never replaces authorization. Packs without the `approval` capability report `planner.pack.security_unhandled`.

### Replay protection

`execution.idempotency` requires a key, a boundary and a positive retention period.

```yaml
idempotency:
  key: client
  boundary: caller
  retention: { seconds: 3600 }
```

A field key is an input port of this operation. Each segment of its path must be required,
singular and non-null. It ends in a scalar value. A client key travels as separate metadata.
A caller boundary uses the stable identity established by the implementation. A tenant boundary
names a scalar provided by a policy guaranteed to pass, for example
`{ policy: { $ref: "#/policies/orders.Member" }, name: tenant }`. Refuse a missing identity or key.

Check access on every attempt. Within the retention period, the same operation, boundary and
key identify one effect. Concurrent requests with identical input share its committed result.
Changed input under the same identity conflicts. Commit the effect and the answer atomically.
After an interruption, reuse a committed result or retry a rolled-back effect. An uncertain
outcome must be resolved before another effect can run. Retention starts at completion.
A key can be used for a new request after expiry.

Framework middleware, guards, queue products, transaction libraries, cache providers, controller classes, decorators, and similar implementation details remain pack concerns.

### Transaction data steps

A transaction query can read and change records itself. All its steps succeed or fail together,
and its events are published only after the commit.

```yaml
steps:
  - name: invite
    kind: get
    target: { $ref: "#/schemas/Invitation" }
    select: [{ field: token, value: { kind: input, path: [token] } }]
    scope: { bindings: [...] }
    failure: { $ref: "#/failures/InviteNotFound" }
    input: { kind: object }
  - name: join
    kind: create
    target: { $ref: "#/schemas/Membership" }
    set: [{ field: role, value: { kind: step, step: invite, path: [role] } }]
    input: { kind: object }
  - name: joined
    kind: emit
    event: { $ref: "#/events/Joined" }
    input: { kind: step, step: join }
```

`get`, `update` and `delete` find one record by a unique key and name the failure for none.
`delete` marks the record when its schema declares soft delete. Each step carries its own `scope`
and passes the ownership, field permission and unique-rule checks of an ordinary operation; only
the operation's `across` crosses owners. A step's record can feed a later step. The operation
declares every failure and event a step names. Schemas with storage hooks are not supported yet.
A pack declares `capabilities.transaction_data_steps` to run them.

### Trusted record scope

An Operation may declare trusted constraints for selecting persisted records. Each binding names a persisted field directly and a value provided by a Policy attached to that Operation:

```yaml
scope:
  bindings:
    - target:
        $ref: "#/schemas/orders.Order"
        field: tenantId
      source:
        policy:
          $ref: "#/policies/orders.CurrentTenant"
        name: tenantId
```

The target Schema must have persistent storage, and the target must resolve to a scalar property with a statically known type. The named Policy must appear in `access.policies`, declare the named value under `context.provides`, and provide a value of the same type. A field may be bound only once per Operation.

Scope is valid for `detail`, `list`, `search`, `update`, and `delete`, which select existing records. A detail/update/delete Operation can use a path ID and body without a query projection; the binding still targets the persisted Schema field directly. When an Operation has query or read projections, clients and packs use their field mappings to identify aliases that expose the scoped field and reject those aliases during request validation. A scoped field is not a caller-controlled filter.

The Policy evaluator supplies the trusted value in operation context. Every declared predicate is combined with ordinary client filters using conjunction. Missing trusted values fail closed. Scope is never inferred from names, roles, Groups, relations, path values, or transport configuration. The Engine validates declarations but does not evaluate Policies or execute database queries; those remain application and pack responsibilities. Operations without `scope` retain their existing meaning.

## Operation-owned facets

There is no root transport registry. Transport reachability belongs to the owning Operation as `facets`, with at most one facet per kind ([decision 0012](../../../design/decisions/0012-facets-tags-roles-port-names.md)).

Each facet (`http`, `websocket`, `rpc`, `schedule`) may carry `tags` (free-form), `notes` and `roles`. Roles are the operation role words, because the facet describes the operation: `http: { method: get, path: /x, roles: [list] }`. The generation context gives each facet `tags`, `roles` and `notes`. Python authors write `Http.get("/x").tags("public").roles("list").notes(Note.Kind.ADVICE, "text")`; the schema `storage` facet also takes `tags`, `roles` (schema role words) and `notes` in the IR.

**An operation with an `http` facet must belong to a feature** (`feature` set). A group-owned operation serves other purposes, such as workflows and events, and is never an HTTP endpoint. Validation fails with `ir.http.feature_required` otherwise.

For example:

```yaml
operations:
  users.CreateUser:
    input:
      schema:
        $ref: "#/schemas/users.CreateUser"
    output:
      value:
        $ref: "#/schemas/users.User"
    facets:
      http:
        method: POST
        path: /users
```

The facet key is its kind, so facets carry no `kind` field. Pack `facet: http|websocket|rpc|schedule` filters match these keys.

### HTTP

HTTP bindings explicitly connect transport sources and responses to named input fields, the whole schema input, or the output.

Example:

```yaml
facets:
  http:
    method: POST
    path: /users
    inputs:
      - port:
          $ref: "#/operations/users.CreateUser"
          direction: input
        source:
          kind: body
    outputs:
      - port:
          $ref: "#/operations/users.CreateUser"
          direction: output
        response:
          status: 201
```

HTTP path/query/header/cookie/body/form/multipart semantics are transport mappings. They do not redefine Operation input meaning.

A `GET` or `HEAD` request has no body, so `body`, `multipart` and `form` bindings are rejected. The Python author places a whole input, recording one explicit binding per field. A name in the address places that field in the path, `path=`, `query=`, `headers=` and `cookies=` place named fields or whole schemas, and `body=RestOf(Change)` sends every other field in the JSON body. A field left unplaced is an error, and `REMAINING` is refused on `get`, `head` and `delete`.

A request uses one body encoding. Send a single required file as a bytes body, or send files and metadata together as multipart with each file bound directly to its own field. A streamed bytes input also occupies the whole body. Each multipart name must be unique in the request and free of double quotes, backslashes and control characters.

```python
Http.patch("/reports/{report_id}").req(query=Change.dry_run, body=RestOf(Change))
# report_id: path (from the address), dry_run: query, every other field: body
```

`HttpScope("/v1").child("/auth")` is the scope `/v1/auth`; it keeps the parent's failure statuses unless it restates them.

A scope can name the schema of its address values: `Org = Api.child("/organizations/{organization_id}", path=OrgPath)`; `query=`, `headers=` and `cookies=` work the same, and the keywords and `input=` are not both written. Nothing is added to an operation for it: every operation under the scope lists the same schema (`input = (OrgPath, DraftFind)`), matched by schema identity, and one that does not is refused with `ir.http.inherited_field_unknown`. A scope that names single fields matches by the same rule: the field's schema is listed in the operation's input, or a listed field projects from that handle.

#### Responses

A response with no `representations` sends no body (`Res(204)`). `exclude` names optional output fields that are never written to the body (`Res(200, drop=(...))`); a server pack that does it declares `response-exclusion`. Without a written response the status is 204 with no output, 201 for a `create`, else 200. Representation kinds include `json-lines`, `json-seq` and `problem`.

```python
facet.res(200, media=JSON, drop=(SignInResult.session_token,))
```

#### Conditional requests

`entity_tag` on a response names a required string output field that is sent as the `ETag`; a read whose `If-None-Match` matches it answers 304 with no body. The input source `precondition` binds one optional string input field to the `If-Match` header; a different current value answers 412. A response declares an entity tag or an `ETag` header, not both (`ir.http.entity_tag_duplicate`). A bad field is `ir.http.entity_tag_invalid` or `ir.http.precondition_invalid`.

```python
Http.put(
    "/drafts/{id}",
    Request(headers=IfMatch(Save.expected)),
    Response(200, Draft, headers=Etag(Draft.revision)),
)
```

#### File answers

`file` on a response names the output field that holds the bytes (`content`, a required file field) and, optionally, required string fields for the suggested `file_name` and the `content_type`. A file answer has no representations and no entity tag (`ir.http.file_response_invalid`).

```python
Http.get("/export", Response(200, Export, file=File(Export.bytes, file_name=Export.name, content_type=Export.kind)))
```

#### Several answers

An operation whose output is a union property can answer differently by outcome. Each output binding then names the union `member` it answers; every member is answered once, and a binding without a member cannot be mixed with bindings that have one (`ir.http.answer_member_invalid`, `answer_member_duplicate`, `answer_member_missing`, `answer_member_mixed`).

```python
Http.post("/export", Response.of(200, Draft, member="draft").or_(202, Job, member="job"))
```

#### Query encoding

`query_style` on an HTTP facet says how the query string carries arrays (`repeat`, `comma` or `brackets`), objects (`flat` or `deep`) and dates (`iso` or `epoch`). Unset means `repeat`, `flat` and `iso`; packs read the effective values. A scope sets it once, and a route may override single settings.

```python
HttpScope("/v1", style=QueryStyle(arrays=REPEAT, objects=DEEP, dates=ISO))
```

#### Paging

A schema field marked `cursor` is the page cursor: an optional string the next page is asked for with. `paging` on a response says where the next cursor travels: `body` (the default, the cursor is an ordinary field) or `link-header` (the cursor is sent as `Link: rel=next` and left out of the body). A `link-header` response needs exactly one optional cursor field in its output schema (`ir.http.paging_invalid`).

```python
class Page(Schema):
    title = Field(Text)
    next = Field(Text).optional().cursor()

HttpScope("/v1", paging=LINK_HEADER)
```

#### Confirmed address values

A path input may name `confirmed_by`, a policy that confirms the address value is the caller's to use. The operation must pass that policy, and the policy must require the bound input field (`ir.http.path_confirmation_invalid`). A failed check answers like a missing record. A request field may not share a name with a value a passed policy provides (`ir.http.context_shadowed`). In authoring, `HttpScope(..., input=Request(path=OrgPath), confirms=Member)` marks every address value the scope places.

#### Credentials

`auth` lists the proofs a route accepts (cookie or bearer). Each call to `issue` appends a binding to the HTTP facet's `issue` list. Raw IR authors must wrap a single binding in a list too. Each binding names a different optional string field on the output. The server sends each present value as a separate secure, HTTP-only cookie and omits all bound fields from the body. An absent value leaves that cookie alone. Use `clear` to expire it. A response may write each cookie once, and an issued field cannot supply a response header.

Cookie requests that change data require an origin check unless the route allows any origin. A pack that enforces these rules declares `credentials`.

```python
Session = Cookie("session", maxage=2_592_000)
Device = Cookie("device", maxage=86_400)
Api = HttpScope("/v1", auth=(Session, Bearer()))
facet.issue(Session, SignInResult.session_token).issue(Device, SignInResult.device_token)
```

```ts
facet
  .issue(cookieCredential("session", { maxAge: 2592000 }), "session_token")
  .issue(cookieCredential("device", { maxAge: 86400 }), "device_token");
```

Both bindings are independent. If two credentials must be mutually exclusive, the operation must reject a result that supplies both.

#### Streams

A named input field or the output may carry `stream: true`: the values arrive over time. JSON-RPC and WebSocket carry both directions. Over HTTP a streamed output names `event-stream`, `json-lines`, `json-seq`, `bytes` or `text`, and a streamed input is a body of one of those except `event-stream`. A stream is not an array, not scheduled and not replayed. A pack that answers once warns unless it declares `streams`.

`execution.stream` bounds and ends a stream. Every field is optional and the whole object requires a streamed input or output.

| Field           | Meaning                                                                                                                                  |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `message_bytes` | The largest message. A larger one fails the call. Each message is validated alone.                                                       |
| `messages`      | The most messages one call carries in each streamed direction.                                                                           |
| `idle`          | A call with no message for this long ends.                                                                                               |
| `buffer`        | Messages held for a slow reader.                                                                                                         |
| `pressure`      | `wait` stops reading the writer until the reader catches up. `fail` ends the call. Needs `buffer`.                                       |
| `half_close`    | `allowed` lets the caller finish sending while it still receives. `refused` does not. Needs a streamed input.                            |
| `partial`       | What the caller sees when the call fails after a message arrived: a typed `failure`, or a normal `end`.                                  |
| `resume`        | `reopen` starts again. `cursor` continues from the last position the caller received, carried in the non-streamed input `resume.cursor`. |

```yaml
execution:
  stream:
    message_bytes: 4096
    buffer: 8
    pressure: wait
    half_close: allowed
    partial: failure
    resume: { kind: cursor, cursor: after }
```

```python
tail.streams(tail.output)
terminal.streams(terminal.input.field(Terminal.keys), terminal.output)
```

### Schedule

A schedule that invokes a semantic capability is Operation-owned:

```yaml
facets:
  schedule:
    schedule:
      kind: daily
      hour: 2
      minute: 30
      time_zone: Africa/Nairobi
```

A daily run uses its named time zone. An interval measures elapsed time. A daily `skipped` says what happens when the local time does not exist that day (`after` runs right after the gap, `skip` drops the day). `repeated` says which of a local time that happens twice runs: `first`, `second` or `both`. Omissions mean `after` and `first`.

| Facet field | Meaning                                                                                                                     |
| ----------- | --------------------------------------------------------------------------------------------------------------------------- |
| `authority` | `system`: a trusted system identity, never a caller.                                                                        |
| `overlap`   | A run that starts before the last ended: `skip`, `queue` behind it, or `allow` both. `allow` needs `execution.idempotency`. |
| `missed`    | Runs missed while the scheduler was down: `skip` them, `catch-up` (run each) or `merge` (run once).                         |
| `batch`     | The most records one run visits, so an expiry sweep stays bounded.                                                          |

An operation that lists `across` needs an authorization policy (`ir.operation.across_requires_authorization`). The Engine reports `ir.schedule.overlap_unsafe` and `ir.schedule.local_time_invalid`.
A scheduled invocation runs as a trusted system identity, including when it submits a background job. This identity grants no automatic access to owned records. An operation working across owners lists the affected schemas in `across` and requires an authorization policy. The pack sees the system identity and the explicit schema list. A pack without schedule support warns.

### WebSocket

WebSocket reachability is Operation-owned. Event emission/listening remains represented through Operation `emits` and Event `listeners`, not duplicated inside WebSocket transport configuration.

`inputs` places each non-streamed input field before any data flows, so access to the named target is decided first. A `path` source binds a `{name}` placeholder of the route. The `opening` source takes the field from the one typed opening message the caller sends first. Every placeholder needs a path binding and every required non-streamed input needs one binding. A streamed field is never bound; its messages follow the opening. `recheck` is how often access is checked again while the connection is open. Omission checks once, when it opens.

```yaml
facets:
  websocket:
    path: /terminals/{terminal_id}
    recheck: { seconds: 30 }
    inputs:
      - port:
          {
            $ref: "#/operations/Interact",
            direction: input,
            field: terminal_id,
          }
        source: { kind: path, name: terminal_id }
      - port:
          { $ref: "#/operations/Interact", direction: input, field: columns }
        source: { kind: opening }
```

The Engine reports `ir.websocket.input_port_invalid`, `ir.websocket.input_port_duplicate`, `ir.websocket.path_input_unknown`, `ir.websocket.path_placeholder_unbound` and `ir.websocket.required_input_unbound`. A live event subscription has its own access and recovery rules under [Events](events.md#live-delivery).

### RPC

An Operation with `facets.rpc` is callable as a JSON-RPC method. The facet names only the method; everything else comes from the Operation itself:

| JSON-RPC part | Comes from                                        |
| ------------- | ------------------------------------------------- |
| method        | `facets.rpc.method`, else `<feature>.<operation>` |
| params        | the Operation `input`                             |
| result        | the Operation `output`                            |
| errors        | the Operation `failures`                          |
| notifications | the Events in the Operation `emits`               |

```yaml
facets:
  rpc:
    method: files.get # optional
```

Rules, checked by validation:

- Without `method`, the method is the owning feature's name, a dot, and the Operation's own name: the part of the registry name after the last dot. `files.Write` in feature `TextFiles` is `TextFiles.Write`, whatever its group is called. Names are used as written, with no case conversion. An explicit `method` always wins, and `rpc: null` (Python `Rpc` opt-out) leaves the Operation out of RPC entirely. The group is never part of the default.
- A method is dot-separated names of letters, digits, `_` and `-`, each starting with a letter. It must not start with `rpc.`, which JSON-RPC reserves (`ir.rpc.method_invalid`).
- Methods are unique across the project, defaults included (`ir.rpc.method_duplicate`).
- RPC methods may share a Failure. Distinct Failures used by RPC methods need distinct codes because the response carries only the code and payload (`ir.rpc.failure_code_duplicate`).
- Like `http`, an `rpc` Operation must belong to a feature (`ir.rpc.feature_required`).
- The facet has no framing or transport fields. Newline-delimited JSON, stdio and sockets are defined by the [JSON-RPC protocol](../protocols/rpc.md) and implemented by packs and their runtime.

A pack selects these Operations with `facet: rpc` and reads `operation.facets.rpc.method`, `operation.input`, `operation.output`, `operation.failures` and `operation.emits` ([Operation context](../context/operation.md)). `operation.emissions` lists each emitted Event with its payload, so a pack can generate the notification types without selecting the Events separately. It follows the Operation's `emits` list; the IR `emissions` bindings (how the payload value is computed at run time) are not projected.

Authoring: `rpc("method")` in TypeScript, `rpc(method="...")` in Python, passed to `.facets({ rpc: ... })` or `.facets(rpc=...)`. The example `source/engine/python/engine/tests/fixtures/projects/rpc-daemon` uses it.

In Python a group, feature or app can offer all of its operations. An operation names another method or leaves itself out. This is an authoring default, so the IR holds the facet on each operation and TypeScript has no counterpart.

```python
daemon.rpc(Rpc())

files.operation("read", Operation())  # <feature>.read, for example Files.read
debug = files.operation("debug", Operation())
debug.facets(OperationFacets(rpc=None))  # not offered
```

## Cost hint

`cost` on an operation or a read is `cheap` or `costly`: a planning hint about the work one call does. It never replaces `most`, paging or relation bounds and never relaxes access. A packaged tool may show it. A derived read keeps its parent's hint unless it sets its own.

```yaml
operations:
  ExportReport:
    cost: costly
```

## Boundaries

Operations reference Properties/Schemas for value meaning, Policies for reusable rules, Failures for declared failure meaning, and Events for occurrences emitted during execution.

Operations do not own those definitions.

Transport is subordinate to Operation meaning. Packs decide how canonical Operations become controllers, RPC procedures, workers, handlers, queues, framework decorators, SDK methods, or other generated implementation artifacts.

## Shared settings

Authoring resolves app, group and feature settings onto each operation; the IR has no per-scope
settings and Packs read only the operation. The closest sign-in requirement wins (operation,
feature, group and its parents, app). Policies and rate limits accumulate, so a narrower scope
cannot drop one; a narrower limit replaces only the one with the same key and window. Applications
that compose the same group and declare different rate limits or policies are an error. HTTP
prefixes stay on the application and group facets and are joined once.

```python
app.rate_limit(limit=100, window=60, key=trusted("client_address"))
auth.feature("Session").policies(Member).authenticated(True)
sign_in.rate_limit(limit=10, window=900, key=sign_in.input.field(SignIn.email))
```

## Unknown properties and unsent filters

`input.unknown_properties` is `reject`, `strip` or `keep`; a schema's `unknown_properties` replaces
it wherever that schema is the input, and omission refuses. Authoring takes the closest scope's
choice. An optional query parameter may set `absent`: `skip` (also the meaning of omission) does not
filter, `empty` matches records whose column is empty, and `require` refuses the request. A value
that was sent, including null, empty text, zero, false or an empty list, is never treated as unsent.

```python
app.unknown_properties("reject")
parent = Parameter(Id, optional=True, absent="empty")
```

## Unique rules

A schema's `unique` lists rules that hold wherever the data is kept. Each names its fields, the
failure a caller sees, and optionally `when`, an expression that says one stored field is or is not
empty. A persistence pack enforces the rule; an operation that creates or updates the schema must
declare the failure.

```python
return SchemaFacets(unique=(Unique(cls.organization, cls.email, when=Pending, failure=AlreadyInvited),))
```

## Soft delete

A schema's `soft_delete` names a nullable instant field and is inherited. Reads and unique rules
skip marked records unless a query sets `include_deleted`, updates and deletes do not select them,
and a hard `delete` is refused. A relation that reaches such a schema needs `include_deleted`.

```python
return SchemaFacets(soft_delete=cls.deleted_at)
```

## Read conditions

A read's `where` is a list of conditions that must all hold. A condition is a comparison, a null check or a group: `all` (every item), `any` (at least one) or `not` (the item is false). Groups nest without limit.

```yaml
where:
  - kind: any
    items:
      - kind: all
        items:
          - {
              kind: comparison,
              column: { field: { $ref: "#/schemas/notes.Note", field: title } },
              operator: contains,
              parameter: q,
            }
          - {
              kind: comparison,
              column: { field: { $ref: "#/schemas/notes.Note", field: state } },
              operator: equal,
              constant: published,
            }
      - kind: not
        item:
          {
            kind: comparison,
            column: { field: { $ref: "#/schemas/notes.Note", field: owner } },
            operator: not-equal,
            parameter: caller,
          }
```

Comparison operators are `equal`, `not-equal`, `less-than`, `less-than-or-equal`, `greater-than`, `greater-than-or-equal` and the text operators `contains`, `starts-with` and `ends-with`. A text operator needs a string parameter. A fixed `constant` is allowed only with `equal` and `not-equal`. A group needs at least one item. Every column inside a group is checked like a top-level one, including its access policies. A backend pack declares `conditions` for groups and `text-match` for the text operators in its query capabilities; a read using either fails to plan on a pack that does not declare it. The same holds for `list-filters` (`in` and `not-in`), `page-numbers` (`pages` paging) and `dynamic` (caller-chosen sort, search and select). In the generation context a group is a predicate with operator `all`, `any` or `not` and an `items` list, and no column.

## Aggregates and exists

Besides `count`, a read can select `aggregate` and `exists` over a relation path. An `aggregate` has a `function` (`sum`, `min`, `max` or `average`), a `field` of the schema the path reaches, a `value` property for the result and an optional `where`. `sum` and `average` need a number field and a number result property; `min` and `max` need a number, string or temporal field and use the field's own property as the result. The result is empty when no record matches, so the derived output field is nullable. A sensitive field cannot be aggregated. `exists` has a boolean `value` property and an optional `where`, and is true when at least one record matches.

```yaml
select:
  balance:
    kind: aggregate
    function: sum
    path:
      [
        {
          field: { $ref: "#/schemas/bank.Entry", field: account },
          direction: reverse,
        },
      ]
    field: { $ref: "#/schemas/bank.Entry", field: amount }
    value: { $ref: "#/properties/primitives/bank.Amount" }
  used:
    kind: exists
    path:
      [
        {
          field: { $ref: "#/schemas/bank.Entry", field: account },
          direction: reverse,
        },
      ]
    value: { $ref: "#/properties/primitives/bank.Flag" }
```

A backend pack declares `aggregates` in its query capabilities; a read using either selection fails to plan on a pack that does not. The generation context gives each one as a selection with `kind` `aggregate` or `exists`, `function`, `target_field`, `path` and `where`.

## Group and distinct

`group_by` lists root fields; the read returns one row per distinct combination of them. The selection is then only those fields (as field selections) and `count` or `aggregate` selections with no `path`, which summarise each group. A count or aggregate with no path is an error on a read with no `group_by`. A grouped read returns many rows, has no keyset or search, orders only by its `group_by` fields, and cannot group by a sensitive field or a field of a related schema.

```yaml
queries:
  shop.ByStatus:
    root: { $ref: "#/schemas/shop.Order" }
    group_by:
      - field: { $ref: "#/schemas/shop.Order", field: status }
    select:
      status:
        kind: field
        column: { field: { $ref: "#/schemas/shop.Order", field: status } }
      orders:
        { kind: count, value: { $ref: "#/properties/primitives/shop.Total" } }
      largest:
        kind: aggregate
        function: max
        field: { $ref: "#/schemas/shop.Order", field: amount }
        value: { $ref: "#/properties/primitives/shop.Amount" }
```

`distinct: true` returns each distinct row of a plain field selection once, for example the values a filter picker offers. A distinct read selects fields of its root only and cannot also group.

A backend pack declares `grouping` and `distinct` in its query capabilities; a read using either fails to plan on a pack that does not. The generation context gives the read plan `group_by` (columns) and `distinct`, and the summaries as selections with `kind` `count` or `aggregate` and an empty `path`.

## List conditions

A condition with the operator `in` or `not-in` compares a column with a list. Its parameter sets `array: true`, and the operation input that feeds it is declared as an array: an inline input port may carry `array` (bounds as on a schema field), as may a schema field. Every other operator takes a parameter that is not a list. A policy value cannot feed a list parameter. `contains-any` and `contains-all` are not conditions, because query columns are stored scalars.

## Projection as a query result

A query-bound operation may return a projection of the query's root instead of a schema derived from the query (`query=`). The projection must have no fields of its own, and the query must select exactly its fields, each as a field of the root with the projection's `from` name and no path.

## Read bases

A read extends one abstract read of the same root with `extends: { $ref: "#/queries/shop.Visible" }`; `abstract: true` marks a base. A base carries conditions, parameters, order, tags, roles and notes and selects nothing; a concrete read selects. The Engine resolves bases once before validation, planning and the generation context: the child gets the base's conditions and parameters first, its own order replaces the base's, and abstract reads are not part of the effective IR. The codes are `ir.query.unresolved_parent`, `ir.query.inheritance_cycle`, `ir.query.parent_concrete`, `ir.query.inheritance_depth_exceeded`, `ir.query.base_root` (a different root) and `ir.query.base_used` (a base used as a read).

```yaml
queries:
  shop.Visible:
    abstract: true
    root: { $ref: "#/schemas/shop.Order" }
  shop.VisibleOrders:
    extends: { $ref: "#/queries/shop.Visible" }
    root: { $ref: "#/schemas/shop.Order" }
    select:
      status:
        kind: field
        column: { field: { $ref: "#/schemas/shop.Order", field: status } }
```

## Keyset paging

A keyset read follows its declared order, with the primary key ascending breaking ties and empty
values sorting last. Only the root's own, non-sensitive columns may order. `keyset.after` names one
optional string parameter carrying an opaque cursor, and an envelope member `next` returns the
following one. A cursor used with other criteria or another caller is refused.

`page` (offset paging) and `keyset` both take `max_limit`, the most rows a caller may ask for, and an optional `default_limit`, the page size when the caller sends none. `default_limit` cannot exceed `max_limit`, and it needs the limit parameter to be optional. The generation context gives the read plan `page` or `keyset` with `default_limit`.

## Paging by page number

An operation that has no `query` may declare `paging: { kind, inputs, outputs, default_limit, max_limit }`: `kind` is `keyset`, `offset` or `pages`; `inputs` maps the roles (`after`/`limit`, `offset`/`limit`, `page`/`size`) to input fields; `outputs` maps `items` (an array field) and the optional `next`, `total`, `pages`, `page`, `size`, `limit`, `offset` to output fields. Each input role uses a distinct field. Numeric roles require scalar integers. A default size requires an optional size or limit field. Invalid declarations produce `ir.operation.paging_invalid`. A query may select an array property.

`owns` names an input field that owns the records the operation creates, for a flow with no signed-in caller. It satisfies the owner check in place of `scope` and `across` (a create assigns its owner from that input); it must be a required, single-valued input and cannot be combined with `scope` bindings or `across` (`ir.operation.owns_invalid`, `ir.operation.owns_exclusive`). `owns_output` names, instead, a required single-valued field of the output that a handwritten body fills with that owner (only on an operation with no query or mutation; not together with `owns`). An operation with no query or mutation may carry a `scope` with any role. The generation context carries `paging` (`kind`, `inputs`, `outputs`, `default_limit`, `max_limit`) and `owns` on the operation.

`most` is the most rows an unpaged read of many rows returns. A read of many rows with no `page`, `keyset`, `pages` or `most` (and that is not an abstract base) is an `ir.query.invalid` error: every read is bounded. The generation context gives the read plan `most`.

`pages: { page: page, size: size, max_size: 100, default_size: 20 }` pages a read by page number, counted from 1. `page` and `size` name two different integer parameters; a missing page is the first, and `default_size` (at most `max_size`) is the page size when none is sent, so `size` must be optional. A read pages by offset, by keyset or by page number, never by several, and the order must be stable as for offset paging. The operation's envelope may map `rows`, `total` (the row count), `pages` (the page count) and `page` and `size` (what was used). The generation context gives the read plan `pages` with `page`, `size`, `max_size` and `default_size`; a pack that cannot page this way fails to plan.

## Sort, search and select chosen by the caller

`dynamic` lets a caller shape a read at request time, independent of `full_text` (which ranks). It holds up to three inputs, each `{ parameter, fields }` with the root fields the caller may name:

```yaml
dynamic:
  sort: { parameter: sort, fields: [{ $ref: "#/schemas/Item", field: title }] }
  search:
    { parameter: search, fields: [{ $ref: "#/schemas/Item", field: title }] }
  select:
    { parameter: select, fields: [{ $ref: "#/schemas/Item", field: title }] }
```

`sort` and `search` are optional single text parameters; `select` is an optional list parameter. The caller sends `sort` as a field name, or `-` and a field name for descending; `search` is matched against its fields; `select` lists the field names the result keeps. A missing input leaves the read as declared. The three are different parameters and none is a paging input. Sort fields must be sortable and search fields searchable for their property type, and no field may be sensitive. The generation context gives the read plan `dynamic` with `sort`, `search` and `select`, each `parameter` and `fields`. Python authors write `Read(...).dynamic(sort=(Params.sort, (Item.title,)), select=(Params.select, (Item.title,)))`.

## Ranked search and facet counts

A many-row keyset query can search text fields on its root. The example below uses the
`FindProfiles` query in the complete IR fixture. Its optional text parameter `q` lets a
caller browse when the value is missing or blank.

```yaml
full_text:
  parameter: q
  fields:
    - { $ref: "#/schemas/UserProfile", field: displayName }
  facets:
    statuses: { $ref: "#/schemas/UserProfile", field: status }
```

Results default to highest relevance first. To let callers select another order, set
`sort` to the name of a required enum parameter. Map every enum value in `orders` to
either `relevance` or a query order on one root field. Include a relevance choice.
The query's common order and primary key break ties. Matching, sorting, counts and the
cursor must respect read policies, record scope, deletion rules and fixed filters.

Bind the operation's envelope to `rows`, `next`, optionally `total`, and exactly one
`facets` member when facets are requested. Its schema contains a required array per
alias. Each bucket has a `value` of the source property's type and an integer `count`.
Nulls have no bucket. Counts cover all matching visible rows before paging, including
the same filters as the hits. A page with no matches returns empty bucket arrays.

## Rate limits

`execution.rate_limits` is a list. Each entry has a count, a window and a key, and every entry must
pass. A key is a required scalar input of the operation, or a named trusted value that the
application supplies, never a request field. A runtime that cannot establish a key refuses the
request.

```yaml
rate_limits:
  - key: { trusted: client_address }
    limit: 100
    window: { seconds: 900 }
```

## Automatic failures and statuses

An app names the failures that follow from what an operation is. Authoring writes them onto the
operations they apply to: `rate_limited` where a limit applies, `unauthenticated` where sign-in is
required, and `not_found` as the missing result of single queries, updates and deletes. Nothing is
added for a kind the app does not name.

A scope's `HttpScope` may map failures to statuses. An operation's own mapping wins, then feature
and operation failure profiles, then the group and its parents, then the app. There are no default
statuses: an automatic failure on an HTTP operation without one is an error.

`failure_fields` names the input a failure belongs to, so that a form can show it there.

```python
app.automatic_failures(unauthenticated=SignInRequired, not_found=NotFound)
app.facets(AppFacets(http=HttpScope("/v1", statuses=(map_failure(NotFound, 404),))))
rename.failure_field(NameTaken, rename.input.field(Project.name))
```

## Policy decisions and inclusion

A policy is decided one way: a `rule`, a deciding operation (`decides`) or handwritten logic
(`custom`). A policy that provides context is decided by the code that supplies it. A policy with
none of these is an error. Any error while deciding denies.

A deciding operation is a read with no writes, events or effects that answers one boolean. Each of
its inputs comes from the policy's required context (the trusted caller) or, by name and type, from
the guarded operation's input.

`includes` means that whoever passes this policy also passes the included ones. Cycles are errors,
and values provided by a policy that another includes cannot be relied on.

```python
Viewer = group.policy("Viewer", custom=True)
Admin = group.policy("Admin", requires=Caller, decides=CheckRole, includes=(Viewer,))
```

## Either-of policy groups

Every entry of `access.policies` must pass. An entry may be `either`, which passes when one of its
policies does; groups do not nest. Nothing a member of a group provides can be relied on, and neither
can values of a policy that another one includes. Templates see every entry as `any_of`.

```python
operation.requires(Verified, either(Author, Admin))
```

In Python and TypeScript each call adds requirements in order. For example,
`operation.requires(Verified).requires(either(Author, Admin))` still requires verification.
An empty `.requires()` leaves existing requirements in place.

## Relaying another application's operation

A relay forwards one named operation to the application that provides it. It can only narrow access. The caller must pass every relay policy, including at least one authorization policy. The provider still checks its own policies, scope and approval against the original caller, target and inputs.

```yaml
applications:
  worker:
    provides: [{ $ref: "#/operations/Run" }]
  api:
    relays:
      - application: { $ref: "#/applications/worker" }
        operation: { $ref: "#/operations/Run" }
        policies: [{ $ref: "#/policies/DeviceOwner" }]
```

A relay to an operation that declares `approval` always keeps the approval exact, and `approvals: exact` says so explicitly: the provider's decision still binds the original caller, target and input values, never the relaying application. `expiry` may shorten, never lengthen, how long the target's decision is honoured. A target that streams requires `streams: true` on the relay. Codes: `ir.application.relay_approval_unneeded`, `relay_expiry_invalid`, `relay_stream_unsupported`.

```yaml
relays:
  - application: { $ref: "#/applications/worker" }
    operation: { $ref: "#/operations/Run" }
    policies: [{ $ref: "#/policies/DeviceOwner" }]
    approvals: exact
    expiry: { seconds: 120 }
    streams: false
```

Each operation has one handler per application. A relay cannot target itself, a second relay or a provider that does not provide the operation. An application can consume the operation from the relay. Selecting dependencies includes the original provider. An application pack without the `relay` capability warns and receives no relay handler.

For the provider `worker` and its registered operation `Run`, Python uses `api.access(AppAccess(worker, operations=(Run,), relay=True, policies=[DeviceOwner]))`. TypeScript uses `api.relays(worker, [run], { policies: [deviceOwner] })`. Listing operations keeps the set explicit when a provider gains a new operation.

## Operation audit

`execution.audit.required: true` requires an audit adapter. Both authors use
`operation.audit()`. A required operation must stop if the adapter cannot accept
the entry. Record exactly five fields.

| Field        | Meaning                                                    |
| ------------ | ---------------------------------------------------------- |
| `operation`  | Declared operation identity                                |
| `time`       | Trusted time of the attempt                                |
| `actor`      | Verified principal, absent when none has been established  |
| `outcome`    | A bounded outcome category, including rejection or failure |
| `request_id` | An opaque identifier generated for this attempt            |

Every attempt, including a cache hit, must pass the audit boundary. Never copy a
client-supplied identity, correlation header, request, response, error message,
target, secret or field value into the entry. The template context exposes the
allowlist as `operation.execution.audit.fields`. Unsupported packs warn.

## Cache isolation and invalidation

A synchronous read with a finite output can declare a positive TTL in seconds.
`execution.cache.shared` defaults to false. Partition private entries by verified
caller, current ownership scope, operation and input. If identity or scope is
unavailable, bypass the cache or deny the request. Recheck access before reuse.
A cache hit cannot bypass a rate limit, audit or policy decision.

Only explicitly public reads may opt into sharing. Authentication, policies, record
scope and sensitive values rule out shared caching. Never store an error, stream,
job handle or replay-protected result as a reusable read.

```python
personal.cache(ttl=30)
catalog.cache(ttl=10, shared=True)
publish.audit().invalidates(personal, catalog)
```

```ts
personal.cache({ ttl: 30 });
catalog.cache({ ttl: 10, shared: true });
publish.audit().invalidates(personal, catalog);
```

Declared writes invalidate cached reads of the same store, including joins and
cascades. The planner also clears reads when it cannot prove the stores are
separate. Handwritten changes declare their targets in `execution.invalidates`.
A committed change clears all affected entries across callers and pages. A
concurrent reader must never repopulate the cache from the previous state.
