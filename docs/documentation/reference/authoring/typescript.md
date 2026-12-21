# @dryvcode/author

Describe your software once, in TypeScript: schemas, operations, events, policies. A compiler lowers declarations into canonical Runtime IR; the Engine and packs generate representation.

## Install

```bash
npm install -D @dryvcode/author @dryvcode/compiler
```

The [TypeScript guide](../../guides/authoring/typescript.md) uses the maintained Todo contract. This package describes meaning; it does not generate code or write files.

The compiler environment check supports project-local and workspace-hoisted Author installations. A symlinked entrypoint is inspected in its source project, matching execution.

## Model

```text
full definitions -> Group registration -> lightweight typed refs
                                      \
                                       -> App composition
```

Groups own full declarations. Registration names supply local identity and return lightweight typed refs. Relationships use those refs rather than raw builders.

```ts
import { dryv, field, property, schema } from "@dryvcode/author";

const shared = dryv.group({ name: "shared" });
const values = shared.properties({
  UserId: property.string.uuid(),
  Email: property.string.email(),
  CreatedAt: property.temporal.instant().precision("millisecond"),
});

const users = dryv.group({ name: "users" });
const schemas = users.schemas({
  User: schema({
    id: field(values.UserId).system(),
    email: field(values.Email),
    createdAt: field(values.CreatedAt).system(),
  }),
});

schemas.User.field("email");

export default dryv.app({ name: "example" }).groups(shared, users);
```

The compiler qualifies local identities at the Author/Runtime boundary:

```text
users + User -> users.User -> #/schemas/users.User
```

Runtime registries remain flat by semantic kind. Group ancestry affects semantic scope, never canonical declaration identity. Group names may contain explicit dot-separated components, such as `api.orders`. Local declaration registration keys remain unqualified; the compiler joins the group identity and local key without inserting an application prefix.

## Registered refs

Reusable declarations must be registered before another declaration can use them as values. Schema field handles are the exception: a schema declaration can expose its stable field identity before registration, so relations can be authored beside their schemas.

```ts
const Id = property.string.uuid();

// invalid: raw definition
// field(Id)

const shared = dryv.group({ name: "shared" });
const values = shared.properties({ Id });

field(values.Id); // valid
```

This rule applies across Schemas, Properties, Policies, Operations, Events, Failures, Workflows, Views, Presentations, Features, and Applications. Schema relation targets may use a declaration's `.field(...)` handle before registration. `unknown()` and `dynamic()` are intrinsic targets and remain inline.

## Properties

`group.properties({...})` classifies reusable value meaning into the canonical registries:

```text
primitives
enums
composites
literals
unions
records
tuples
generics
temporal
```

Use `property.enum(["active", "disabled"])` when the member keys and string values
are identical. Use `property.enum({ InProgress: "in-progress" })` for custom keys.
List shorthand replaces hyphens between letters or digits with underscores.
For example, `["in-progress"]` produces the IR key `in_progress` and the value
`"in-progress"`. Derived keys must be unique. Explicit mapping keys and derived
keys use ASCII letters, digits, and underscores, starting with a letter or
underscore. Pack templates can render `in_progress` as `IN_PROGRESS` or
`inProgress` and still serialize the original value.

There are no reusable `unknown` or `dynamic` registries.

Examples:

```ts
const base = shared.properties({
  Id: property.string.uuid(),
  Name: property.string(),
  Count: property.number.nonNegativeInteger(),
  Active: property.literal("active"),
  CreatedAt: property.temporal.instant().precision("millisecond"),
});

const advanced = shared.properties({
  Coordinates: property.composite({
    x: field(base.Count),
    y: field(base.Count),
  }),
  Identifier: property.union({
    discriminant: "kind",
    members: { id: base.Id, active: base.Active },
  }),
  Pair: property.tuple(base.Id, base.Active),
  Labels: property.record(base.Id, base.Name),
  Box: property.generic.define((T) => property.composite({ value: field(T) })),
});
```

Generic applications consume a registered generic definition and registered arguments:

```ts
shared.properties({
  UserBox: property.generic.apply(advanced.Box, [schemas.User]),
});
```

Properties may carry their property-specific description/examples/lifecycle semantics. Universal `tags` and structured `notes` are only exposed where the Runtime contract supports them; they are not silently accepted on Properties or Expressions.

## Expressions

Expressions are named reusable declarations with a closed Dryv vocabulary.

```ts
import { context, expression, value } from "@dryvcode/author";

const expressions = users.expressions({
  IsOwner: expression.equal(
    context("actor", "id"),
    context("resource", "ownerId"),
  ),
  CurrentDate: expression.date(
    expression.inTimeZone(expression.now(), "Africa/Nairobi"),
  ),
  DefaultName: value("unknown"),
});
```

Registered Expression refs are consumed by Policy rules, temporal dynamic bounds, Schema defaults, and composite invariants. There is no arbitrary custom-AST escape hatch.

## Policies

Policies are reusable semantic requirements, not framework guards or middleware definitions.

```ts
const policies = users.policies({
  CanRead: policy()
    .requires({ actor: schemas.User, resource: schemas.User })
    .provides({ id: values.UserId })
    .rule(expressions.IsOwner),
});
```

A Policy may intentionally have no rule. Context values are registered Property/Schema refs and rules are registered boolean Expression refs.

Groups and Applications may also declare scope policies:

```ts
users.policies(policies.CanRead);

dryv.app({ name: "example" }).groups(users).policies(policies.CanRead);
```

Effective inherited scope is Runtime/inspection responsibility; Authoring records only the declared scope.

## Schemas

Schema field meaning is flat in Author state and canonical Runtime IR. There is no field `usage` wrapper.

```ts
const users = dryv.group({ name: "users" });
const schemas = users.schemas({
  User: schema({
    id: field(values.UserId).system(),
    email: field(values.Email)
      .optional()
      .nullable()
      .find({ filter: ["equal", "contains"], sort: true, search: true }),
    names: field(values.Name).array({ min: 1 }),
  }),
});
```

Field helpers include:

- `.required()` / `.optional()`;
- `.nullable()`;
- `.array(...)`;
- `.default(...)`;
- `.system()` / `.fixed()`;
- `.find(...)`;
- `.sensitive()`;
- `.policy(...)`;
- `.relation(...)` / `.related(...)`;
- `.sources(...)`;
- `.tags(...)` / `.explain(...)` where Runtime field metadata is supported.

The retired `.mutation(...)` shortcut is intentionally not supported.

Use `.asRef()` on a named Schema created by `group.schema(name, fields)` to
reuse its typed effective fields in projections, nested fields and operations.

### Effective field references and relations

`SchemaDeclaration.field(...)` and `SchemaRef.field(...)` represent semantic effective-field identity. A declaration can provide handles before it is registered; use a callback for forward or self references. The compiler emits `{ $ref: <schema>, field: <name> }`, not a physical `/fields/...` pointer.

```ts
const Entity = schema({ id: field(values.UserId) }).abstract();
const Membership = schema({
  ownerId: field(values.UserId).relation({
    target: Entity.field("id"),
    cardinality: relation.manyToOne(),
    onDelete: relation.restrict(),
  }),
});

const entities = users.schemas({ Entity, Membership });
```

### Operations: one input, one output

An operation takes one input, like a component's props, and returns one output:

```ts
const accountApi = users.feature("AccountApi");
const CreateUser = accountApi.operation(
  "CreateUser",
  operation()
    .input(schemas.CreateUserRequest)
    .output(schemas.User)
    .facets(({ input, output }) => ({
      http: http("POST", "/users")
        .input(input, body())
        .output(output, respond(201)),
    })),
);
```

The facet callback receives the operation's typed ports. Use the registered
operation ref in `app.provides(CreateUser)` to publish it explicitly.

```ts
const UpdateUser = operation()
  .input({ userId: sharedProperties.Id, body: userSchemas.UpdateUserBody }) // named fields
  .output(userSchemas.User);
const FindUsers = operation()
  .input(userSchemas.UserListQuery)
  .output(userSchemas.UserList); // one schema

UpdateUser.facets({
  http: http("PATCH", "/users/{userId}")
    .input(UpdateUser.in.userId, path()) // the path name defaults to the field name
    .input(UpdateUser.in.body, body())
    .output(UpdateUser.out, respond(200)),
});
FindUsers.facets({
  http: http("GET", "/users")
    .input(FindUsers.in, queryObject())
    .output(FindUsers.out),
});
```

### Trusted record scope

Bind a persisted Schema field to a named value from a Policy that the Operation requires:

```ts
const currentTenant = policies.CurrentTenant;
const ListOrders = operation()
  .role("list")
  .input(schemas.OrderQuery)
  .output(schemas.OrderRead)
  .requires(currentTenant)
  .scope({
    target: schemas.Order.field("tenantId"),
    source: { policy: currentTenant, name: "tenantId" },
  });
```

Use multiple binding objects for multiple persisted fields. The compiler preserves the explicit schema-field and Policy references, sorts canonical bindings deterministically, and omits `scope` when none is declared. Runtime validates role, persistence, references and types. Authoring does not evaluate Policies or execute queries; the generated application must obtain trusted values from its Policy evaluation context and apply the constraints.

`Op.in.<field>` refers to one field, `Op.in` to a whole schema input, and `Op.out` to the output. `idempotentBy("userId", { boundary: "caller", retention: 3600 })`, `source.resolve(op).output().input("userId", source.value())` and `part.invoke(op, { userId: "contextName" })` also use field names.

### Field-local sources

There is no root Source declaration or `group.sources(...)` registry. Source meaning belongs to the Schema field that consumes it.

```ts
const operations = users.operations({
  ListStatuses: operation().output(statusSchemas.StatusList),
});

users.schemas({
  Filter: schema({
    status: field(values.Name).sources({
      choices: source.options(operations.ListStatuses).output(),
    }),
  }),
});
```

Input bindings use `source.value()` for the consuming field value or `source.field(() => schemaRef.field(...))` for another effective Schema field. If a source operation has exactly one output, the compiler may infer it; otherwise `.output(...)` is required.

### Storage facets

There is no root Storage declaration or storage registry. Portable storage semantics belong to `schema.facets.storage`.

```ts
const stored = users.schemas({
  User: schema({
    id: field(values.UserId),
    email: field(values.Email),
  }).facets({
    storage: storage("users")
      .primaryKey("id")
      .indexes({ fields: ["email"], unique: true }),
  }),
});
```

Concrete stored Schemas require a storage name. Abstract Schemas may contribute inherited storage rules without a concrete name.

To rename a stored table or field without losing data, record the previous name: `storage("writers").renamedFrom("authors")` and `field(values.Name).renamedFrom("title")`. In Python: `dryv.Storage("writers").renamed_from("authors")` and `dryv.Field(text).renamed_from("title")`. See [renames](../ir/schemas.md#renames).

An index may reference a registered boolean expression as its partial-index predicate:

```ts
const rules = users.expressions({
  Active: expression.equal(
    expression.context("value", "status"),
    expression.value("active"),
  ),
});

storage("subscriptions").indexes({
  fields: ["accountId"],
  unique: true,
  where: rules.Active,
});
```

### Projection selectors

Projection selection is Author-only convenience. The compiler resolves selectors against effective source fields and emits explicit canonical `projection.fields`.

```ts
users.schemas({
  UserRead: schema({}).projection(
    projection(stored.User)
      .purpose("read")
      .pick("id", "email")
      .rename({ email: "contactEmail" })
      .usage({ email: { optional: true } }),
  ),
});
```

Supported helpers are `.pick(...)`, `.omit(...)`, `.rename(...)`, `.usage(...)`, `.purpose(...)`, and `.policies(...)`. Projection-from-projection, projection inheritance, abstract projections, projection storage facets, unknown selections, and output collisions are rejected.

## Universal semantic metadata

The hardened Runtime contracts currently expose universal metadata on:

- Application;
- Group;
- Policy;
- Schema;
- Schema/composite fields.

Authoring uses:

```ts
const users = dryv
  .group({ name: "users" })
  .tags("domain")
  .explain("info", "User capabilities");
```

Tags are normalized deterministically. Explanations compile as `{ kind, text }`. Empty/default metadata is omitted.

## App composition

The root App is the canonical root Application composition.

```ts
export default dryv
  .app({ name: "example", description: "Example" })
  .groups(shared, users)
  .policies(policies.CanRead)
  .facets({ http: { root: "/api" } });
```

The App composes Groups, policies, HTTP scope, features and surfaces. Presentations belong to Views and bind them to Surfaces. The App is not a separate semantic model.

## Next

Docs: https://docs.dryvcode.com · Compiler: [`@dryvcode/compiler`](https://www.npmjs.com/package/@dryvcode/compiler) · Python version: [`dryv-author`](https://pypi.org/project/dryv-author/)

## Authoring conveniences

All of these lower to the same explicit IR; packs never see the sugar.

- **Group-owned declarations.** `group.schema("Name", fields)` creates and registers a schema in one step (the string is the registered name). `group.property/expression/policy/failure/event/operation/view/workflow(name, declaration)` do the same and return the ref. The plural forms (`group.schemas({...})`) remain.
- **Rules.** `schema.check((v) => v.a.lt(v.b))` builds a boolean rule over effective fields; `schema.rule("Name", (v) => ...)` registers it in the schema's group and attaches it as an invariant. Operands offer `eq ne lt lte gt gte isNull isNotNull in notIn between add subtract multiply divide and or not implies`; `when.all/any/not/allOrNone/exactlyOne/atMostOne` combine them.
- **Rule templates.** `rule.ordered("from", "until")`, `rule.differs(a, b)`, `rule.atLeastOne/exactlyOne/atMostOne/allOrNone(...fields)` are the bodies of `schema.rule("Name", ...)` for the checks schemas repeat. Each expands to plain conditions; the rule is registered as `<Schema><Rule>`, so one rule name can be used by many schemas of a group.
- **Names.** Authoring names may be camelCase (`effectiveFrom`); relational packs read the snake_case form (`effective_from`), including in `CHECK` expressions (`path.snake`).
- **Storage verbs.** `storage(name).index("a", "b").unique("code").where(rule)`; `.noOverlap/.acyclic/.sameAs` add storage constraints. Storage stays separate from the schema (`.facets({ storage })`).
- **Relations.** `belongsTo(Target, Key)` is a many-to-one reference (`restrict` lifecycle written explicitly); `belongsTo(self, Key)` is a self-reference, `belongsTo(() => Target, Key)` a lazy one. `belongsToUsing(Key, defaults)` binds the key once. `field(...).maybe()` is optional plus nullable.
- **Deferred relations.** `field(...).deferredRelation({ to, reason })` documents a relation to a target that does not exist yet; validation fails once it does.

## Coordinated applications

Use `dryv.project(...).apps(...)` when several applications share one authoring entrypoint.
A project is an explicit compilation container, not a synthetic application in Runtime IR.
Create apps first, use `app.group(...)` to create and attach local groups, or attach reusable
neutral groups with `app.groups(...)`. The same shared group compiles once even when several
apps include it. Distinct groups claiming the same canonical name are rejected.
Group names may contain explicit dot-separated components such as `api.orders`; declaration
local names still cannot contain dots. No application prefix is inserted automatically.
The canonical identity remains the explicit group name followed by the local name.

```typescript
const domain = dryv.group({ name: "domain" });
const api = dryv.app({ name: "api" }).groups(domain);
const apiOrders = api.group({ name: "api.orders" });
const database = dryv.app({ name: "database" }).groups(domain);
export default dryv.project({ name: "shop" }).apps(api, database);
```

Default-export one app or one project. Independent apps may keep separate entrypoints in named
authoring sources. Sharing a group alone does not define inter-application operation routing.

## Operation participation

An application explicitly `provides` operation contracts or `consumes` an operation from a named
provider application. Use `.provides(op)` in both SDKs. To call another app, TypeScript uses `.consumes(providerApp, op)` and Python uses `.access(AppAccess(provider_app, operations=(op,)))`.
For example, a database service provides CreateOrder, the API consumes that capability and provides
its own CreateOrder interface, and Web consumes the API interface. Canonical ports and policies
stay shared; client, endpoint and persistence packs generate different sides. Consuming a contract
never implies hosting it. Different semantic behavior uses a separate operation contract.
The Engine rejects missing provider applications, missing operations, unprovided operations and
ambiguous provider choices. Reciprocal runtime connections are allowed. Group membership does not
implicitly provide an operation or grant database access.

## Logical stores

Declare named stores once on the root app/project. Entity storage can select a store; the nearest
group storage facet provides its default. A schema override wins. Store identity is separate
from namespace/table name. Apps explicitly declare read/write access; sharing a group grants no
SQL access. Foreign-key relations keep their existing meaning and cross-store foreign keys fail.
Use `enforcement: reference` and an explicit provided resolver operation for application-enforced
cross-store links. Such links retain a typed key and emit no SQL foreign key.

The [applications/stores cookbook](../../concepts/applications/stores-and-evolution.md)
explains current application/store ownership and distinguishes Engine migration planning from external Client execution. For runnable Python composition, follow [Store](../../../../examples/store/README.md).

### Query-derived read contracts

Register a named read with `group.queries(...)` or `feature.queries(...)`. Use
`readQuery.from(entity)` with a registered schema ref. Select named fields from
the row callback and reference declared parameters in predicates. Keep field
handles, parameters, and result names in the authored casing. SQL repository
packs choose the physical column naming convention independently.

```ts
const { SchemesByPrefix } = reference.queries({
  SchemesByPrefix: readQuery
    .from(Scheme.asRef())
    .params({ prefix: Code })
    .where((row, args) => [row.fields.code.compare("starts-with", args.prefix)])
    .select((row) => ({ code: row.fields.code, title: row.fields.title })),
});
const { SchemeRow } = reference.schemas({
  SchemeRow: schema.fromQuery(SchemesByPrefix),
});
const ListSchemes = reads.operation(
  "ListSchemes",
  operation()
    .input({ prefix: Code })
    .output(SchemeRow, { array: true })
    .query(SchemesByPrefix, ({ input }) => ({
      parameters: { prefix: input.prefix },
    })),
);
```

For a relation traversal, supply the foreign-key field handle and the target
schema to `row.follow(...)`. For reverse traversal, use `row.reverse(...)` with
the foreign-key field and its owning schema. Runtime checks that the chosen
path agrees with the authored relations. Register a schema for each nested
selection with `schema.fromQuerySelection(queryRef, ...selectionPath)`.

Summarise related records with `sum`, `average`, `min`, `max` and `exists` on a related row. Each takes a
field of that row and the property of the result (`min` and `max` use the field's own property, `sum` and
`average` a number property; `exists` takes a boolean property), plus an optional filter.

```ts
{
  Accounts: readQuery.from(Account.asRef()).select((row) => {
    const entries = row.reverse(Entry.field("account"), Entry.asRef());
    return {
      id: row.fields.id,
      balance: entries.sum(entries.fields.amount, Amount),
      used: entries.exists(Flag),
    };
  });
}
```

Query-derived schemas describe result shapes. Executing a bound query requires
a repository generator or a service implementation.

## Shared failure mappings

Define transport mappings once and opt a feature into database defaults for its mutations.

```ts
const standardHttp = failureProfile().http(
  mapFailure(NotFound, 404),
  mapFailure(Conflict, 409),
);
const postgresWrites = failureProfile().database(
  databaseFailure("unique", Conflict),
  databaseFailure("referenced", Conflict),
);
const folders = filesystem.feature("Folders").failureDefaults(standardHttp, {
  writes: postgresWrites,
});
```

HTTP defaults are included when a failure is declared on the operation or named by its
missing-result binding, a check, or an effective database mapping. Hard deletes inherit
`referenced` rules. Create, update, and soft delete inherit the other write rules.
Use `.useFailures(profile)` to opt one operation into an additional profile.
A constraint-specific mapping precedes broad mappings. Use the authored PostgreSQL
constraint name in `databaseFailure("unique", FolderCodeTaken, { constraint: "folder_code" })`.
Explicit operation mappings override defaults with the same key. Conflicting inherited
mappings at the same key fail authoring. Profiles expand into the existing operation IR.

### Share a request schema with a named read

```ts
const SchemeQuery = reference
  .schema("SchemeQuery", {
    code: dryv.field(Code).optional(),
  })
  .extends(PageInput)
  .asRef();

const { Scan } = catalogue.queries({
  Scan: dryv.readQuery
    .from(Scheme)
    .input(SchemeQuery)
    .where((row, args) => [row.fields.code.compare("starts-with", args.code)])
    .select((row) => ({ code: row.fields.code })),
});

const Browse = catalogue.operation(
  "Browse",
  dryv
    .operation()
    .input(SchemeQuery)
    .output(SchemeCollection)
    .queryFromInput(Scan, { envelope: { schemes: "rows" } }),
);
```

Pass the same registered schema to both builders. The compiler expands inherited or
projected scalar fields into canonical parameters and operation bindings. TypeScript
checks argument names and value types. The compiler checks schema identity and
rejects nullable, array, and nested fields on this path. Use explicit parameter
bindings for renamed parameters, trusted policy values, or requests with extra fields.

## Storage descriptions

Use `.stores({ main: { namespaceDescriptions: { reference: "Shared reference data" } } })`
for explicit SQL namespace descriptions. Schema `.description(...)` documents the table;
`field(value).description(...)` documents an individual column. A reusable property's
existing description is the column fallback. Relation options accept `description` for
foreign-key constraints, and `.indexes({ fields: ["code"], description: "Lookup by code" })`
documents an index. These are optional metadata; SQL rendering remains the pack's responsibility.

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

## Constraint descriptions

Use storage `.describeConstraint(name, text)` after declaring a named constraint.
Schema `.invariant(name, rule, { description: "...", message: "..." })` keeps meaningful
database documentation separate from the user-facing validation message. Both remain
optional metadata in canonical v1alpha1 contracts.

## Ordered transactional queries

Register a transactional query beside ordinary read queries. The callback records symbolic
calls; it does not run database work while authoring. Both schemas below and the called
operations are ordinary previously registered refs:

```ts
const queries = content.queries({
  Publish: transactionQuery({ store: "main", isolation: "serializable" })
    .input(shapes.PublishInput)
    .output(shapes.Publication)
    .steps((tx) => {
      const draft = tx.call("draft", operations.GetDraft, {
        id: tx.input.draftId,
      });
      const publication = tx.call("publication", operations.CreatePublication, {
        draftId: draft.id,
      });
      tx.call("mark", operations.MarkPublished, {
        id: draft.id,
        publicationId: publication.id,
      });
      return publication;
    }),
});
```

Expose it with `operation().input(shapes.PublishInput).output(shapes.Publication).query(queries.Publish)`.
The exposing operation owns authorization, retry, timeout and idempotency. All database calls
join one store/connection; external work and waits belong to workflows. `tx.require`,
`tx.evaluate` and `tx.branch` use named expressions. `tx.savepoint(name, scope => ..., {recover})`
permits explicitly typed local recovery. Branch/savepoint values cannot escape their scope.
Use `.at("field")` when a schema field collides with a helper method name.

A workflow step may opt into `.compensate(undoOperation).input(index, source)`. Workflow
`.onFailure("compensate")`, `.onCancel("compensate")` and `.onRaceLoss("compensate")` select
separate recovery policies. Omitting these declarations preserves existing behavior. SQL
rollback handles uncommitted work; compensation is new durable work after a previous commit.

## Portable execution requirements

`transactionQuery({store: "main"})` leaves isolation unspecified in authored meaning.
A selected implementation advertises its baseline. PostgreSQL retains read-committed;
`snapshot` is an explicit requirement and maps to PostgreSQL repeatable-read. Existing
explicit SQL isolation values retain their meaning. Nested units inherit explicit outer
requirements; incompatible requirements fail instead of being weakened. Backend capabilities
must reject unavailable savepoints and isolation before rendering.

Custom operations can declare `.effects({reads: ["main"], writes: ["main"],
transaction: "participant"})`. These are typed requirements, not executable source.
An external effect cannot participate in an atomic database transaction. Usage implementation
bindings explicitly select application, function or procedure placement. A custom application
binding names a package/root-alias module and symbol; native bindings name a namespace and
routine. These contracts do not supply an implementation automatically.

## Storage change hooks

Storage facets may attach existing operations with explicit event, timing and coverage:

```ts
storage("publications").hook("AuditInsert", {
  event: "insert",
  timing: "after",
  coverage: "managed-writes",
  operation: operations.RecordAudit,
  inputs: { publicationId: { source: "current", path: ["id"] } },
});
```

Sources are `current`, `previous` and `change-id`. Insert hooks cannot read a previous row;
delete hooks cannot read a current row. Hook inputs must match the operation's existing input
contract. Before/after hooks join the write transaction and can reject it. `after-commit`
records durable work for separate execution with fresh authorization. `all-writes` is an explicit
guarantee: PostgreSQL can use native row triggers, while MongoDB supports this coverage only
through after-commit change streams. A synchronous all-write requirement never falls back to
an asynchronous observer. Recursive declared mutation/hook graphs are rejected.

Query `.rules(booleanExpressions...)` adds boolean filters using named local `record`/`schema`
expressions. Select a computed value with `row.compute(expressionRef, valueTypeRef)`; Engine
validates its result type and prevents sensitive/read-policy field bypass. These expressions
use the same bounded canonical operators as checks and transaction plans.

Set `lifecycle: "objects"` on a `schema.views` entry to select the dedicated database-object
pack and its observed lifecycle. Existing entries default to `migrations` and retain the
existing narrow SQL migration subset. One physical object must have one lifecycle owner.

A same-store relation with `enforcement: "reference"` and no application resolver is a logical,
joinable reference. It does not promise a database foreign key. Forward traversal is nullable
because the referenced row may be absent. Cross-store references still require an explicit
application resolver and cannot participate in native same-store joins.

Nullable unique keys may select null equality explicitly:
`storage("nodes").unique("parentId", "code").nullsNotDistinct()` or
`.indexes({ fields: ["parentId", "code"], unique: true, nullsNotDistinct: true })`.
This lowers to canonical `nulls_not_distinct: true`; it is invalid on a nonunique index.
PostgreSQL 15+ implements it with `NULLS NOT DISTINCT`. Omitting it retains existing semantics.
Packs must implement the guarantee explicitly; MongoDB requires an explicit missing/null mapping.
Schema `.tags("guard:area")` already lowers to canonical metadata available as `schema.tags`
in pack templates. Use named contracts for behavior, and tags for advisory project metadata.

## Replay protection

```ts
submit.idempotentBy(submit.inputField("draft").at("reference"), {
  boundary: { policy: policies.Member, name: "tenant" },
  retention: 3600,
});
refresh.idempotentBy({ client: true }, { boundary: "caller", retention: 60 });
```

The first operation uses a required input field within a trusted tenant. The second uses a separate client key for each caller. Both require explicit retention in seconds. See [replay protection](../ir/operations.md#replay-protection) for conflicts and expiry.

## Timeouts and retries

```ts
app.timeout(30);
reports.timeout(10).retry({ maxAttempts: 3, backoff: 1 });
exportReport.timeout(60).retry({ maxAttempts: 1 });
```

The reports feature allows three attempts including the first. The export operation overrides both settings and allows one attempt of up to 60 seconds. See [timeouts and retries](../ir/operations.md#timeouts-and-retries) for the safety checks applied after inheritance.

## Ranked search

The `Search` schema supplies a text query, a required sort enum, an integer page size
and an optional cursor. Use the stored entity's fields for matching and grouping.

```ts
const queries = group.queries({
  Find: readQuery
    .from(models.Item)
    .input(models.Search)
    .select((row) => ({ id: row.fields.id, title: row.fields.title }))
    .fullText((row, args) => ({
      parameter: args.q,
      fields: [row.fields.title, row.fields.body],
      facets: { kinds: row.fields.kind },
      sort: args.sort,
      orders: {
        relevance: row.relevance(),
        name: row.fields.title.order("asc"),
      },
    }))
    .keyset((args) => ({ limit: args.limit, after: args.after, maxLimit: 50 })),
});
```

Use `queryFromInput` with the envelope mapping
`{ rows: "rows", next: "next", total: "total", counts: "facets" }`.
The [facet counts](../ir/operations.md#ranked-search-and-facet-counts) apply to all
eligible hits before the cursor and page size.

## Reads: paging, list inputs and caller-chosen inputs

`readQuery` takes the list operators `in` and `notIn` on a column, array parameters (`{ value, optional: true, array: true }`, or an array field on an input schema), `defaultLimit` on `page` and `keyset`, `pages` for page-number paging, and `dynamic` for a caller-chosen sort, search and select:

```ts
readQuery
  .from(models.Item)
  .params({
    names: { value: values.Text, optional: true, array: true },
    sort: { value: values.Text, optional: true },
    page: { value: values.Count, optional: true },
    size: { value: values.Count, optional: true },
  })
  .where((row, args) => [row.fields.name.in(args.names)])
  .select((row) => ({ name: row.fields.name }))
  .orderBy((row) => [row.fields.name.order("asc")])
  .pages((args) => ({
    page: args.page,
    size: args.size,
    maxSize: 100,
    defaultSize: 20,
  }))
  .dynamic((row, args) => ({
    sort: { parameter: args.sort, fields: [row.fields.name] },
  }));
```

## Python-only for now

These Python authoring features have no TypeScript spelling yet: `Read.find` and the derived filter inputs, `Read.absent`, `Stream(...)` on an input or output, `Owner` inferred from a policy slot, `dryv.author.unknown`, groups written as classes, schema class words, `@condition` with `EMPTY` and `NOW`, and facet `tags`/`roles`/`notes`. A TypeScript project states the same meaning through the explicit forms above and the IR.
