# dryv-author

Describe your software once, in Python: schemas, operations, events, policies. The `dryv` CLI compiles it and generates code from it with reusable packs. It mirrors the TypeScript author (`@dryvcode/author`) with Pythonic names, so both produce the same result.

## Install

```bash
uv add --dev dryv-author dryv-compiler     # or: pip install dryv-author dryv-compiler
npm install -g @dryvcode/cli
dryv init --author python --author-path author.py --yes
```

Requires Python 3.11+. Create `author.py` with the example below (it must expose one module-level app or explicit project), then run `dryv validate` and `dryv plan`. Run `dryv docs authoring` for tips. This package only describes meaning; it does not generate code or write files.

Use `prop.enum(["active", "disabled"])` when the member keys and string values
are identical, or `prop.enum({"InProgress": "in-progress"})` for custom keys.
List shorthand replaces hyphens between letters or digits with underscores.
For example, `["in-progress"]` produces the IR key `in_progress` and the value
`"in-progress"`. Derived keys must be unique. Explicit mapping keys and derived
keys use ASCII letters, digits, and underscores, starting with a letter or
underscore. Pack templates can render `in_progress` as `IN_PROGRESS` or
`inProgress` and still serialize the original value.

## Example

```python
from dryv.author import (
    body,
    dryv,
    field,
    http,
    operation,
    path,
    policy,
    prop,
    respond,
    schema,
    scope_binding,
    storage,
)

users = dryv.group("users")
accounts = users.feature("Accounts")  # features are registration scopes

ids = accounts.properties({"Id": prop.string.uuid(), "Name": prop.string()})
models = accounts.schemas(
    {
        "User": schema(
            {
                "id": field(ids.Id).system(),
                "name": field(ids.Name).query(filter="*", sort=True),
            }
        ).facets(storage=storage("users").primary_key("id")),
    }
)

create = operation().role("create").inputs(models.User).outputs(models.User)
create.facets(
    http=http("POST", "/users")
    .input(create.input(0), body())
    .output(create.output(0), respond(201)),
)
accounts.operations({"CreateUser": create})

users.schemas({"AuditEntry": schema({"id": field(ids.Id)})})  # group-owned: no feature

tenant_policy = accounts.policies({"CurrentTenant": policy().provides({"tenantId": ids.Id})})
get_user = (
    operation()
    .role("detail")
    .inputs(id=ids.Id)
    .outputs(models.User)
    .requires(tenant_policy.CurrentTenant)
    .scope(scope_binding(models.User.field("id"), tenant_policy.CurrentTenant, "tenantId"))
)
accounts.operations({"GetUser": get_user})

app = dryv.app("accounts").groups(users)
```

The entrypoint configured in `dryv.yaml` must expose exactly one module-level app or explicit project. It may import ordinary modules; every registration records the caller's file and line.

## Partial index predicates

Pass a registered boolean expression handle in the index mapping's `where` key:

```python
from dryv.author import expression

rules = users.expressions(
    {"Active": expression.equal(expression.context("value", "status"), expression.value("active"))}
)
storage("subscriptions").indexes({"fields": ["accountId"], "unique": True, "where": rules.Active})
```

The predicate reads the owning Schema's `value` context and is validated like a schema invariant.

## Ownership

Registering through `group.feature("Name")` makes the group the declaration's `group` and the feature its `feature`. Registering directly on the group leaves it group-owned. A declaration can belong to one group and at most one feature.

## API map (TypeScript → Python)

| TypeScript                                            | Python                                                     |
| ----------------------------------------------------- | ---------------------------------------------------------- |
| `property.string.uuid()`                              | `prop.string.uuid()`                                       |
| `property.number.integer({ range: { min: 0 } })`      | `prop.number.integer(range={"min": 0})`                    |
| `field(x).createOnly()`                               | `field(x).create_only()`                                   |
| `.query({ filter: ["notEqual"] })`                    | `.query(filter=["not-equal"])` (`not_equal` also accepted) |
| `expression.and(...)`, `.or(...)`, `.not(...)`        | `expression.all_of(...)`, `.any_of(...)`, `.not_(...)`     |
| `operation().async()`                                 | `operation().async_()`                                     |
| `operationStep`, `waitFor`, `outputFrom`, `inputFrom` | `operation_step`, `wait_for`, `output_from`, `input_from`  |
| `group.policies(ref1, ref2)`                          | same: a mapping registers, refs set scope policies         |
| `.scope({ target, source: { policy, name } })`        | `.scope(scope_binding(target, policy, name))`              |

An Operation scope binds a persisted Schema field to a named value declared in an attached Policy's `provides` context. Use one binding helper per field. The compiler lowers these to the same canonical scope contract as TypeScript and omits the scope when undeclared. Runtime validates declarations; the application remains responsible for Policy evaluation and conjunctive query execution.

## Next

Docs: https://docs.dryvcode.com · Compiler: [`dryv-compiler`](https://pypi.org/project/dryv-compiler/)

## Coordinated applications

Use `dryv.project(...).apps(...)` when several applications share one authoring entrypoint.
A project is an explicit compilation container, not a synthetic application in Runtime IR.
Create apps first, use `app.group(...)` to create and attach local groups, or attach reusable
neutral groups with `app.groups(...)`. The same shared group compiles once even when several
apps include it. Distinct groups claiming the same canonical name are rejected.
Group names may contain explicit dot-separated components such as `api.orders`; declaration
local names still cannot contain dots. No application prefix is inserted automatically.
The canonical identity remains the explicit group name followed by the local name.

```python
domain = dryv.group("domain")
api = dryv.app("api").groups(domain)
api_orders = api.group("api.orders")
database = dryv.app("database").groups(domain)
project = dryv.project("shop").apps(api, database)
```

When a project is exposed, its explicitly composed apps may also be module-level names. Multiple
project roots are rejected. Without a project, the existing single-app entrypoint rule applies.

## Operation participation

An application explicitly `provides` operation contracts or `consumes` an operation from a named
provider application. Use `.provides(op)` and `.consumes(provider_app, op)` in both SDKs.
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

The [applications/stores cookbook](../../../../../docs/guide/applications-stores-and-evolution.md)
shows both language spellings, usage activations, separate connection outputs and migration steps.

## Named reads

Register a read using `group.queries(...)` or `feature.queries(...)`.
`read_query(entity)` takes a registered schema. Use
`row.column(entity.field("name"))` to select or filter a field. Register
`schema_from_query(query_ref)` to use the resulting shape in an operation.

```python
schemes = reference.queries(
    {
        "Schemes": read_query(entities.Scheme)
        .params({"prefix": properties.Code})
        .where(
            lambda row, args: [
                row.column(entities.Scheme.field("code")).compare("prefix", args["prefix"]),
            ]
        )
        .select(lambda row: {"code": row.column(entities.Scheme.field("code"))}),
    }
)
rows = reference.schemas({"SchemeRow": schema_from_query(schemes.Schemes)})
list_schemes = operation().inputs(prefix=properties.Code).output_array(rows.SchemeRow)
list_schemes.query(schemes.Schemes, parameters={"prefix": list_schemes.input(0)})
```

Persisted operations can bind `read_query(...)` results or `mutation.create/update/delete/soft_delete`.
Use `assign(field_handle, from_input(operation.input(index)))`, generated UUID/current-instant
assignments, literals, database defaults or policy-provided values. `.mutation(activity)`,
`.check(boolean_expression, failure)` and `.database_failures(database_failure(...))` compile
into the same v1alpha1 contracts as TypeScript. Engine validates selectors, assignments,
nullability, required policy context, result shape and explicit failure mappings before packs run.

## Shared failure mappings

```python
standard_http = failure_profile().http(map_failure(not_found, 404), map_failure(conflict, 409))
postgres_writes = failure_profile().database(
    database_failure("unique", conflict),
    database_failure("referenced", conflict),
)
folders = filesystem.feature("Folders").failure_defaults(standard_http, writes=postgres_writes)
```

Use `operation.use_failures(profile)` for operation-specific opt-ins. Shared HTTP defaults
apply to declared failures and those inferred from missing-result bindings, checks, and
database mappings. Hard deletes inherit reference conflicts. Other mutations inherit the
remaining write rules. Constraint-specific rules take precedence over broad rules.
Explicit operation mappings override inherited rules with the same key.

## Storage descriptions

`store(namespace_descriptions={"reference": "Shared reference data"})` explicitly describes
SQL namespaces. Schema `.description(...)` documents a table and
`field(value).description(...)` documents a schema column, overriding the property's description.
A field's `.relation(..., description="Owner reference")` describes its foreign-key constraint.
Storage `.indexes({"fields": ["code"], "description": "Lookup by code"})` documents an index.
Descriptions are optional; Authoring does not render SQL or choose output paths.

## Schema storage partitioning

Use `.partitioning(partitioning(strategy="range", keys=["day"],
series=partition_series(start="2026-01-01", end="2027-01-01", unit="month",
name="captures_{year}_{month}")))` on `storage(...)`. The functions `partition`,
`list_bound`, `range_bound`, `hash_bound` and `default_bound` author explicit or nested
partitions. RANGE bounds are tuples (`lower=[...], upper=[...]`); LIST has one key,
while RANGE/HASH accept composite keys. These compile to canonical storage facets;
usage does not supply a competing layout. The Engine validates effective keys and
expands bounded calendar series deterministically. SQL rendering stays in packs.

## Named storage constraints

Storage builders support `references(name, fields=[...], target=schemas.Parent,
target_fields=[...], description=...)`, `same_as(name, field=..., match=[...])`,
`acyclic(name, field=...)` and `no_overlap(name, start=..., end=..., scope=[...])`.
These compile named canonical constraints; backend support is validated separately.
Use `.describe_constraint(name, text)` or a declaration's `description=` argument for
meaningful constraint documentation. Schema `.invariant(name, rule, description=...)`
keeps database documentation separate from its user-facing validation message.

## Ordered transactional queries

Use `transaction_query(store="main", isolation="serializable")` in the existing query registry.
The callback builds a declarative program and never executes SQL while authoring:

```python
def publish(tx: TransactionBuilder) -> object:
    draft = tx.call("draft", operations.GetDraft, {"id": tx.input.draftId})
    publication = tx.call("publication", operations.CreatePublication, {"draftId": draft.id})
    tx.call("mark", operations.MarkPublished, {"id": draft.id, "publicationId": publication.id})
    return publication


queries = content.queries(
    {
        "Publish": transaction_query(store="main", isolation="serializable")
        .input(shapes.PublishInput)
        .output(shapes.Publication)
        .steps(publish)
    }
)
```

Import `TransactionBuilder` and `transaction_query` from `dryv.author`. Existing operation,
schema and store refs remain authoritative. Expose the query through
`operation().inputs(shapes.PublishInput).outputs(shapes.Publication).query(queries.Publish)`;
one unnamed schema input now lowers to canonical `input.schema`.

`tx.require`, `tx.evaluate`, `tx.branch` and `tx.savepoint(..., recover=[...])` model typed
checks, expressions, conditional scopes and optional savepoint recovery. Symbolic values
must not be evaluated by Python conditionals; use named expressions. Scope-local values
cannot escape a branch/savepoint. `.at("field")` provides explicit field-path access.

Workflow steps may declare `.compensate(undo_operation).input(index, source)`. Workflow
`on_failure("compensate")`, `on_cancel("compensate")` and `on_race_loss("compensate")`
are independent opt-ins. An SQL transaction rolls back uncommitted work; optional compensation
executes new business operations to undo already committed effects.

## Portable execution requirements

`transaction_query(store="main")` leaves isolation unspecified; PostgreSQL keeps its
read-committed baseline. Use `isolation="snapshot"` for an explicit snapshot requirement.
Nested units inherit outer requirements and incompatible explicit requirements fail.
Custom operations declare `.effects(reads=("main",), writes=("main",),
transaction="participant")`. External effects cannot join database transactions.
These declarations describe requirements; target implementations remain explicit Usage bindings.

## Storage change hooks

Use `storage("publications").hook("AuditInsert", event="insert", timing="after",
coverage="managed-writes", operation=operations.RecordAudit,
inputs={"publicationId": change_binding("current", "id")})`. Import `change_binding` from
`dryv.author`. `current`, `previous` and `change-id` sources compile to the same contracts as
TypeScript. Timing and coverage are explicit, and unavailable change rows are rejected.

Read queries support `.rules(boolean_expression)` and computed selections through
`row.compute(expression_ref, value_type_ref)`. Expressions use local `record`/`schema` contexts
and are typechecked by Engine. A schema view with `lifecycle="objects"` uses the explicit object
pack; existing views retain migration ownership and its supported subset.

A nullable unique key can use
`storage("nodes").indexes({"fields": ["parentId", "code"], "unique": True}).nulls_not_distinct()`
or the index input key `nulls_not_distinct=True`. This matches TypeScript and is invalid for
nonunique indexes. PostgreSQL 15+ renders `NULLS NOT DISTINCT`; other targets must explicitly
implement the guarantee. Schema `.tags("guard:area")` remains visible as `schema.tags` to packs.
