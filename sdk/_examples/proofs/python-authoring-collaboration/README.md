# Python authoring collaboration and capability examples

A runnable consumer suite for typed authoring with predictable defaults. These examples now
import the production `dryv.author` package; the separate preview implementation has been removed.
The production rewrite is in progress, and full capability acceptance remains incomplete.

The active work uses an [authoring/compilation checklist](authoring_checklist.json).
Authoring is checked first; compilation follows as a separate pass. Review the new
[property matrix](capability_examples/propertymatrix.py) for individual property declarations.
IR correctness and generation verification are separate follow-up work.
The [transaction matrix](capability_examples/transactionmatrix.py) covers operation port/result
variants, nested value bindings and isolation choices; the [mutation matrix](capability_examples/mutationmatrix.py)
shows named value ports and top-level schema-field assignments, including null and arrays.
The checklist's limitation ledger records precise unsupported path/root cases, rather than
counting those as missing supported implementation.
The [field contracts example](capability_examples/fieldcontracts.py) shows sources, reverse
navigation, deferred relationships, field modifiers and generated spatial values. Cyclic
schema/operation references use ordinary explicit annotations for both Python typecheckers.
The [schema/projection example](capability_examples/schemacontracts.py) covers inheritance, metadata,
all purposes, opaque projection consumers and typed query-result paths.
The [maintained catalog consumer](../../../../source/plugins/authoring/python/compiler/tests/fixtures/catalog_app.py)
now uses public authoring imports throughout; the adjacent frozen reference is retained for later
semantic verification.

Read the [failures, remaining work and migration prerequisites](STATUS.md) for the current
acceptance status. Regression checks pass, but full inventory acceptance still fails; this
suite does not yet establish complete production capability coverage.

Start with [stores](collaboration/stores.py), [reusable properties](collaboration/values.py),
the [abstract task](collaboration/task_base.py), its [workspace ancestor](collaboration/workspace_task.py),
and [schemas and their facets](collaboration/models.py).
For a small standalone example using the full facade, read [typed lookup](capability_examples/lookup.py).
The [projection transaction](capability_examples/projectionflow.py) shows a builder-selected schema
passed through an operation and returned as a whole value, without invented class attributes.
Broader examples cover [coordinated composition](coordinated/author.py),
[reporting](capability_examples/reporting.py), [workflows](capability_examples/approval.py), and
[interaction and themes](capability_examples/interaction.py). A small
[nested compensation example](capability_examples/nestedcompensation.py) isolates explicit undo
bindings from the larger approval workflow.
[Named structured values](capability_examples/structured.py) demonstrate nested schema/composite
paths in expressions, transactions, computations, workflows and event payloads.
[Inherited read contexts](capability_examples/readownership.py) show a computation and rule
authored against an abstract base and safely reused by its stored descendant.

Additional focused examples show [typed policy contexts](capability_examples/policycontexts.py),
[selective field filters](capability_examples/fieldfilters.py),
[transaction construction](capability_examples/construction.py),
[parallel workflow joins](capability_examples/joins.py), and
[group-owned applications](capability_examples/groupapps.py).

Then read [behavior](collaboration/behavior.py), [HTTP and absent ports](collaboration/ports.py),
and the [app entrypoint](author.py). The [design decision](../../../../docs/reference/decisions/0021-python-authoring-design.md)
records ownership, defaults, typing guarantees, and limitations.

## Run

From the repository root after setup:

```bash
uv run --project source/plugins/authoring/python/compiler python sdk/_examples/proofs/python-authoring-collaboration/check.py
```

This checks Ruff, positive and marked-invalid consumer examples in mypy and Pyright, runtime
regressions, real Python subprocess compilation, Engine validation, and independent Python/TypeScript
semantic parity. No Platform services, database, or generated application are needed.

Inspect the Engine-validated IR:

```bash
uv run --project source/plugins/authoring/python/compiler python sdk/_examples/proofs/python-authoring-collaboration/check.py --ir
```

## Choose your imports

The complete collaboration example now uses direct declaration classes and small domain
imports. Public modules live under `dryv.author`, with grouped contracts and implementation
modules inside the independently installable author distribution.

```python
from dryv.author.schema import Field, Schema
from dryv.author.schema import helpers as sh
from dryv.author.operation import Operation
from dryv.author.operation import helpers as oh
from dryv.author.http import Http, body, respond
from dryv.author.storage import Storage
```

`sh` and `oh` are local aliases for real modules. Schema helpers expose `Facets`, `Role`, `Filter`, `Relation`, `relation`, and
`project_field`; operation helpers currently expose `Facets`. These names configure or
connect schema-owned meaning without adding them all to each import statement. Declaration constructors such as `Field` stay direct imports;
HTTP mappings and storage builders stay in their own domains. Helpers hold no application
state and do not attach configuration by being imported or constructed.

The simple import is still fully supported:

```python
from dryv.author import dryv
```

Existing names such as `dryv.field`, `dryv.operation`, `dryv.app`, `dryv.SchemaFacets`, and
`dryv.OperationFacets` still work. Both styles share the same classes and lowering. You can
mix them across modules or use the facade throughout. Existing facade regression tests are
retained, and equivalent declarations from either style produce identical semantic IR.

Declaration constructors use PascalCase; actions such as `bind`, `body`, and `respond`
remain lowercase. Domain modules are singular; actual collections such as `Stores` stay
plural. `Field` and `Operation` are real typed class constructors, including all four
present/absent port combinations. `App` remains recognizable by the actual compiler.

## Enum values and projected fields

Import the values directly when that is clearest:

```python
from dryv.author.schema import Field, Relation, Schema, relation
from dryv.author.schema import helpers as sh
from dryv.author.schema.role import ENTITY
from dryv.author.schema.purpose import READ
from dryv.author.query.filter import CONTAINS, EQUAL


@collaboration.schema("Task", role=ENTITY)
class Task(WorkspaceTask):
    title = Field(Title).query(filter=(EQUAL, CONTAINS))


@collaboration.projection("TaskSummary", source=Task, purpose=READ)
class TaskSummary(Schema):
    id = Field.project(Task.id)
    title = Field.project(Task.title)
```

The complete example retains direct `Relation` and `relation` imports. A projection declares
its source at the schema level; `Field.project(source_field)` selects each member, preserving
its value type, nullability, ownership, and explicit output name. This does not construct an
entire projection or infer a new property. Unsupported modifiers on projected fields remain
errors, and existing source-mismatch/duplicate-selection checks still apply.

Namespace imports remain available without importing the enum class:

```python
from dryv.author.schema import role
from dryv.author.query import filter

# role=role.ENTITY
# Field(Title).query(filter=(filter.EQUAL, filter.CONTAINS))
```

| Choice              | Direct value imports                                          | Namespace import                                  |
| ------------------- | ------------------------------------------------------------- | ------------------------------------------------- |
| Schema role         | `from dryv.author.schema.role import ENTITY`                  | `from dryv.author.schema import role`             |
| Field query filters | `from dryv.author.query.filter import CONTAINS, EQUAL`        | `from dryv.author.query import filter`            |
| Participation       | `from dryv.author.operation.participation import PARTICIPANT` | `from dryv.author.operation import participation` |
| Isolation           | `from dryv.author.transaction.isolation import SERIALIZABLE`  | `from dryv.author.transaction import isolation`   |
| HTTP status         | `from dryv.author.http.status import OK`                      | `from dryv.author.http import status`             |

These are existing typed enum members, not strings or new enum types. Values from the wrong
domain are rejected by both checkers. `query.filter` contains only the currently supported
string-filter choices; it does not promise additional numeric or date operators. HTTP statuses
use Python 3.11 spellings and retain `Http.Status` identity; validated integer codes also work.
The examples use direct constants, including `respond(OK)` and `transaction=PARTICIPANT`.

The enum classes, previous direct exports, schema helper spellings, `dryv.project_field(...)`,
and the simple `dryv` facade remain available. `dryv.Field.project(...)` is the same method;
there is one projection implementation and no extra canonical declarations.

## Author stores once

```python
from dryv.author.app import App
from dryv.author.store import Store, Stores


class CollaborationStores(Stores):
    main = Store("main")


app = App("collaboration").groups(collaboration).stores(CollaborationStores)
```

The collection contains user-authored declarations, not SDK-defined store names. Its members
carry explicit identity, configuration, and source origins. Attribute names and collection
names do not add canonical prefixes. A single composed store becomes the app default.
With several stores, choose one using `.stores(Collection, default=Collection.main)` or make
references explicit. Neither the spelling `main` nor composition order selects a default.
Store collections cannot be instantiated, inherited, or share one descriptor.

Schemas can now omit repeated store references:

```python
@collaboration.schema("Task", role=ENTITY)
class Task(WorkspaceTask):
    title = Field(Title)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("tasks"))
```

An explicit schema store wins over the nearest group default, which wins over the app
default. A group chooses its storage facet through
`group.facets(dryv.GroupFacets(storage=dryv.StorageScope(store=Collection.audit)))`.
A schema exception uses `Storage("audit_log", store=Collection.audit)`.

Defaults resolve during snapshot capture against the completed composition. Group selections
lower to existing canonical storage facets. Transactions and explicit effect flags lower to
concrete store references. Multiple stores without a default are valid until an omitted
reference needs resolution. All referenced stores must be composed by the consuming app.

`dryv.project(...).apps(first, second)` checks shared groups together. Different app defaults
for the same group require an explicit group choice. Separate captures do not retain another
app's interpretation. A group default grants no app access and adds no schema storage facet.
Abstract storage rules still contain no concrete placement.

## Storage identity and self matches

```python
Storage("tasks").identity(cls.id).unique(cls.id, cls.workspace_id).same(
    "ParentWorkspace",
    through=cls.parent_id,
    match=(cls.workspace_id,),
)
```

`identity(...)` names the fields identifying a persisted record. Composite identities use
several handles, such as `.identity(cls.task_id, cls.prerequisite_id)`. `unique(...)` stays
unchanged. These source names lower to the existing canonical `primary_key` and `same-as`
contracts; neither broadens database support or promises a MongoDB mapping. Existing
`primary_key(...)` and `same_as(..., field=...)` calls remain supported through the same
implementation, including when using the simple `dryv` facade.

When a concrete schema has a local storage declaration with a table name:

1. Its explicit identity wins; otherwise an inherited identity remains implicit.
2. With neither, exactly one existing required, non-null scalar property field named `id`
   or `_id` is selected. Names are case-sensitive; there are no other candidate spellings.
3. Two eligible candidates are an error requiring `.identity(...)` explicitly.
4. No eligible candidate leaves identity unspecified. Consumers requiring an identity must
   diagnose that absence.

Abstract schemas and schemas without concrete local storage receive no automatic identity.
An inherited field can be selected on a concrete leaf, but inherited keys are never
redeclared. The default adds no fields, values, generators, persistence facets, schema roles,
access grants, or effects. The compiled `primary_key` is explicit. Selection runs after all
local hooks have been lowered, uses fresh states, and is independent of declaration order;
registered descriptors and reused facet builders do not retain inferred choices.

User, Workspace, and Membership demonstrate automatic `id` selection. TaskBase explicitly
declares the inherited identity, while TaskDependency explicitly declares its composite one.

`same(..., through=..., match=(...))` requires a declared self relation and resolving match
fields. Cross-schema matches use `references(...)` instead. Typecheckers reject wrong
argument kinds, but field ownership and relation meaning remain capture/compiler checks.
The explicit constraint name is still a user-defined string, validated at runtime.

## Multilevel inheritance and bounds

The cross-module example is now:

```text
TaskBase (abstract: id and identity)
  └─ WorkspaceTask (abstract: workspace field/relation and unique key)
       └─ Task (concrete: task fields, table and local constraints)
```

Each schema emits only local fields, facets and relations plus its immediate `extends`.
Parent hooks are not replayed against a child. WorkspaceTask resolves its relation's
cross-module Workspace target when its local hook is lowered, after registration. Typed
inherited field access through Task preserves the derived reference without mutating bases.
The concrete table receives its inherited rules through canonical Engine resolution.

Single registered-parent inheritance also applies to ordinary non-stored schemas. Multiple
inheritance, overrides, missing parents, inherited key redefinition, and extending a concrete
stored schema remain invalid under the existing author/Engine rules.

Both prototype registration and the Engine allow up to **64 authored schema levels**,
including root and leaf but excluding the Python framework `Schema`. The Engine iteratively
checks cycles, unresolved parents and depth before recursive semantic processing. Invalid
graphs return graph diagnostics first; they do not proceed to the remaining validators.
Boundary tests cover 64, 65, and 1,500 levels, cycles, missing parents and declaration order.
This is an inheritance safeguard, not a general limit for every semantic graph.

## Workspace references

`same` applies to a self relation, such as a task's parent. A relationship to another
schema needs an explicit composite reference:

```python
Storage("task_dependencies").references(
    "TaskWorkspace",
    fields=(cls.task_id, cls.workspace_id),
    target=(Task.id, Task.workspace_id),
)
```

For a constraint that follows an existing field relation, reuse its target:

```python
Storage("task_dependencies").references(
    "TaskWorkspace",
    through=cls.task_id,
    match=(cls.workspace_id, Task.workspace_id),
)
```

This is storage configuration: it does not add or change a field relation. The relation on
`task_id` supplies `Task.id`; the additional pair supplies the workspace match. Multiple
pairs use `match=((cls.workspace_id, Task.workspace_id), (cls.region_id, Task.region_id))`.
The explicit `fields`/`target` form remains available without a navigable relation. The two
forms cannot be mixed, and `through` requires at least one additional matching pair.

Resolution runs after local hooks have been collected, including inherited relations, and
produces the same existing composite constraint. Missing relations, wrong target owners,
duplicate fields/names, unreachable targets and mixed source owners are rejected. Registered
builders remain unchanged across snapshots. Both forms still affect existing Engine join
planning as well as foreign-key planning; neither executes enforcement by itself. Python
checkers validate field argument kinds, not per-pair property compatibility or ownership.

This maps fields positionally and lowers to existing canonical `references` constraints.
The target schema comes from the typed target fields, which must have one registered owner.
Both tuples must be non-empty, equally sized, and free of duplicates. Source fields must
belong to the configured schema; target registrations must be reachable from the app.
Per-position property compatibility is not advertised as a Python static typing guarantee.

Both dependency endpoints now reference `(Task.id, Task.workspace_id)`. The nullable assignee
references `(Membership.id, Membership.workspace_id)`. Task and Membership explicitly declare
unique `(id, workspace_id)` keys. Field relations remain separately declared; a storage
constraint does not add navigation or infer relationships.

Prototype capture rejects `same` (and its existing `same_as` spelling) when its local relation targets another schema. The
regressions first reproduced missing workspace join predicates and foreign keys incorrectly
targeting `task_dependencies`; correct declarations now pass independent Engine join and
foreign-key snapshot checks. The full collaboration IR is compiled through the subprocess.

The foreign-key snapshot test supplies physical namespaces and excludes the independent
`acyclic` constraint because current PostgreSQL migration mapping does not support that
advanced constraint. This is reference-specific planning evidence, not a claim that the
complete task-tree constraint is enforced by generated SQL or a running database.

## Typed contexts and read shapes

```python
class MemberContext(Context):
    workspace_id = slot(WorkspaceId)
    user_id = slot(UserId)


WorkspaceMember = collaboration.policy("WorkspaceMember", provides=MemberContext)
```

`tx.policy(WorkspaceMember, MemberContext.workspace_id)` retains the property value type and
checks ownership. Context slots replace repeated names and property arguments. Expression
contexts can include schema slots; explicit access such as
`context.field(WorkspaceCheck.request).field(MoveTaskInput.workspace_id)` retains field types.
Guards bind slots using `dryv.bind(...)` rather than string-key dictionaries. Field bindings and
context bindings are different contracts. Context classes do not register canonical schemas.

Read unchanged fields with `Read(Task).select(Task.id, Task.title)`. For nested results:

```python
@shape(source=User)
class UserView(Shape):
    display_name = column(User.display_name)


@shape(source=Membership)
class AssigneeView(Shape):
    user = related(Membership.user_id, UserView)


@shape(source=Task)
class TaskView(Shape):
    id = column(Task.id)
    title = column(Task.title)
    assignee = related(Task.assignee_id, AssigneeView)


TaskList = collaboration.read("TaskList", Read(Task).select(TaskView))
```

Shape members define output names. Shapes lower to existing read selections, not extra
canonical schemas or executable row classes. The compiler/Engine validates relation targets
and result meaning. Recursive shapes and descriptor reuse are rejected. Contexts and shapes
support direct subclasses only; they do not borrow schema inheritance rules.

## Explicit behavior and interfaces

```python
ChangeTaskParent.effects(
    reads=True,
    writes=True,
    transaction=PARTICIPANT,
)

app.access_store(write=True)
```

`True` declares an effect on the group's/app's effective store. False or omitted effect flags
mean no effects; explicit store tuples select exceptions. Writes imply neither reads nor
participation. Participation defaults to forbidden. App access requires an explicit call;
its omitted store uses only the app default. Read defaults to true and write to false.

Transactions omit their store when a default is available. The example retains
`isolation=SERIALIZABLE`; omission requests no stronger isolation. Transaction
callbacks build once per snapshot after resolution, never execute database work, and cannot
retain symbolic values between scopes. Input/output schemas remain required for a transaction
query by the current IR. Operation ports themselves can be absent, and outputless calls return
`None` without placeholder schemas.

```python
from dryv.author.http import Http, body, respond
from dryv.author.operation import helpers as oh

MoveTask.facets(
    oh.Facets(
        http=Http.post("/tasks/move")
        .input(MoveTask.input, body())
        .output(MoveTask.output, respond(Http.Status.OK))
        .failure(Forbidden, status=Http.Status.FORBIDDEN),
    )
)
```

HTTP verbs use short factories (`get`, `post`, `put`, `patch`, `delete`, `head`, `options`,
`trace`), not enum arguments. General input/output mappings stay explicit. `body()` and
`respond(status)` retain the documented JSON representation default; integer statuses are
also accepted. `Http.Status` exposes standard-library statuses without an extra HTTP import.
`path(name)`, `query(name)`, and `header(name)` bind typed input-field handles.
Attached HTTP builders are frozen and belong to one operation.

Schema roles, participation, isolation, and supported string query operators use domain enums.
Keep strings for authored names, constraints, table names, transaction steps, failure codes,
routes, external parameter names, descriptions, and literal values. No identity is inferred
from Python variable names.

## Meaning and evidence

The example declares users, workspaces, memberships, nullable task parents/assignees, workspace
consistency constraints, an acyclic parent tree, a task projection, a related-data read,
policy requirements, failures, and a serializable move-task contract. Single schema inheritance
emits canonical `extends`, with only local fields serialized. Hooks contribute local facets
and relations; inherited hooks are not replayed against descendants.

Earlier IR changes moved store placement to group facets. The latest multilevel example adds
an abstract schema and moves workspace declarations to that ancestor; its structural digest
changes from `b88a8df5…` to `fe651c73…`, while effective concrete fields, identities, indexes
and constraints match the preceding example.
Concrete entity store assignments are unchanged, and full semantic digests match after
normalizing only that placement difference. Five independent parity fixtures compare the
preview with existing Python and TypeScript declarations, including contexts, nested reads,
effects, transactions, multilevel inheritance, identity defaults, references, absent ports,
store defaults, and HTTP facets.

Source origins, explicit identities, and deterministic compilation survive the adapter and
subprocess boundary. Collection executes no hooks. Fresh snapshots detach mutable literals
and restore snapshot-local resolution even after errors. The design-review matrix has a
regression check requiring every facade and domain export to be documented.

## Limits and review boundary

This is a graph of contracts. It does not execute policy evaluation, SQL transactions, custom
handlers, backend constraints, or concurrency tests. The dependency-edge schema does not
establish a dependency DAG or forbid self-edges. A declared tree constraint is not that guarantee.

Properties also cover named composites, records, typed pairs, temporal values and canonical
generic applications in focused examples. This remains selected coverage, not the complete
official type family. The [status ledger](STATUS.md) distinguishes unfinished adapters,
missing evidence and specific existing contract limitations.
Distinct UUID properties still have Python `str` values. Optionality describes presence and
is separate from nullability. Projection usage modifiers are local; other field modifications remain prohibited, and a
source field cannot be selected twice under different aliases in this preview. Arbitrary dictionary selections do not infer attributes. Deep expression/mutation paths and
production wheel typing remain unfinished; branches/savepoints and non-JSON representations have
focused examples but still need exhaustive parity evidence. Standard checkers need no custom plugin.

Narrow existing authored-reference/compiler changes carry a whole schema input or top-level
input field through the existing subprocess codec. This adds no Runtime IR family or semantic
extension. The prototype's `.raw` objects and inherited SDK infrastructure are adapter internals,
not a second redesigned public API. Production integration remains subject to example review.

## Official capability expansion

The [coordinated example](coordinated/author.py) demonstrates explicit create projections,
policy rules, field ports, cross-store reference resolvers and app consumption.
`coordinated_author.py` and `coordinated_reporting.py` are subprocess entrypoints. Tests
compare them with unchanged source from the official TypeScript coordinated project.

[capabilities.json](capabilities.json) tracks both official SDKs' public export/member
surfaces. Its coverage test detects API drift; it does not assert that every row is
implemented. Decision 0021 lists completed and remaining capabilities. Full SDK coverage
and production integration remain unfinished.

Projection purpose is now required (`schema.purpose.READ`, `CREATE`, `EDIT`, `QUERY`,
`CUSTOM`). Class members provide statically known fields; `Projection(Source)` builders
provide explicit pick/omit/rename/policies/usage without invented attributes. Typed mutation
assignments, event emissions, additional transport facets, basic property families, storage
partitioning and transaction child scopes have focused regression examples in
`tests/test_expanded_capabilities.py`.

## Completion-stage review examples

Review [advanced values](capability_examples/advanced.py), [reporting](capability_examples/reporting.py),
[approval workflows](capability_examples/approval.py), and [interaction/themes](capability_examples/interaction.py).
Each has a root `*_author.py` subprocess entrypoint. Their tests compile the actual source and
validate it with the Engine; basic query/workflow/theme fixtures additionally match independent
TypeScript and official Python digests.

For transaction authoring, review [literal and object construction](capability_examples/construction.py)
and [guards, evaluation, branches and savepoints](capability_examples/controlflow.py).
`tx.literal(...)` preserves its Python value type; `tx.object(Schema, bind(...))` returns a typed
whole-object `Construction`. Construction does not execute a schema class or promise navigable
members. Explicit null remains a canonical literal. Neither helper adds effects, participation,
access or persistence.

The full construction example matches independent native Python declarations. TypeScript digest
equality covers the shared subset; a separate fixture reproduces its existing record-literal
lowering defect rather than hiding that difference. The control-flow example matches independent
TypeScript declarations, including explicit recovery failures and both branch arms. Savepoints
and guards are contracts; these callbacks construct meaning rather than running transactions.

The [semantic catalog](semantic_capabilities.json) groups exported surfaces into review families,
retaining individually covered/uncovered variants. Discovery uses the TypeScript compiler API and
includes nested Python namespaces. A family cannot be marked implemented while variants remain
uncovered. Many families remain partial/missing: this is not a full-coverage acceptance claim.

Use `Field(Text).array().nullable()` for a nullable array. Field nullability applies to the whole
array; `Type.ref(Text).nullable().array()` instead explicitly describes nullable elements in a type
expression. The reversed field-modifier order is rejected to avoid the old incorrect typing claim.
Canonical generics do not promise inferred Python attributes; direct serialized-state construction
of type expressions or tokens is not an authoring API. The unsupported `Output` field collection
was removed: operations keep one explicit schema/property output or no output.

Features now expose the same typed declaration registration contracts for their supported owned
kinds, while group facets/surfaces/themes remain on groups. Storage hooks use
`bind(operation.input.field(Input.id), Change.current(cls.id))` with explicit event, timing and
coverage; they add no effects or handlers. Failure payloads and scalar transaction-call results
also have independent official Python parity tests.

The [object computation example](capability_examples/objectcomputation.py) adds schema and
projection-valued calculations, transaction evaluation and schema-valued computed read fields.
No extra property or schema is manufactured. Builder projection contexts remain whole opaque
values. Engine validation explicitly rejects whole-root computed reads; schema-valued local
fields remain supported. The example has independent TypeScript digest equality and actual
subprocess/Engine validation.

The [join example](capability_examples/joins.py) demonstrates two explicit all-join result ports
and a first-success winner, with separately declared compensation and race-loss handling.
The [array path example](capability_examples/arraypaths.py) uses `item(index)` only where canonical
field cardinality guarantees the element. Both examples have independent TypeScript digest equality
and subprocess/Engine validation. Optional/null collections and unbounded indexes remain rejected.

The [query matrix](capability_examples/querymatrix.py) demonstrates all stored-read comparison
operators, nullable numeric fields, optional parameter handles, Enum constants and an explicit
unique `zero_or_one()` result. It matches independent TypeScript meaning and actual subprocess
validation. Temporal parameters are supported; temporal literal constants retain an explicit Engine
restriction. Stored-read operators remain separate from schema field-query filter capabilities.

The [group application example](capability_examples/groupapps.py) uses
`experience.application("Api")` to register a typed `App` in a group. Provision, consumption,
surfaces, stores and access remain separate declarations. Capture visits the complete reachable
graph without duplicating applications or leaking project defaults into later snapshots.

[Behavior metadata](capability_examples/behavior_metadata.py) demonstrates typed policy roles,
descriptions, tags and explanations on policies, failures and events. Use
`from dryv.author.policy.role import AUTHORIZATION` or the complete `dryv.PolicyRole` facade.
These declarations supply no authorization, event delivery or operation implementation.

[Reusable invariants](capability_examples/invariantshape.py) use an explicitly authored composite
property as the `value` contract. Each target schema must satisfy its fields, canonical references,
presence, nullability and cardinality before the existing rule can be attached. Extra target fields
are allowed; source descriptors and canonical inheritance remain unchanged.

For full coverage acceptance, run `python capability_inventory.py --require-complete` in the proof
environment. It still fails while missing/partial inventory families remain. That status is separate
from the regression suite and the repository checks.

The [composition matrix](capability_examples/compositionmatrix.py) shows feature ownership,
explicit parent composition, shared authored stores, provider/consumer applications, policy
attachment and workflow execution configuration. Compile its project from
`compositionmatrix_author.py`. HTTP scope configuration uses `app.Facets` and `http.Scope`;
it remains separate from operation transport mappings and store access.

The [workflow matrix](capability_examples/workflowmatrix.py) covers payload/listener kinds,
named scalar and schema ports, absent ports, role/metadata contracts, guarded transitions and
nested typed event correlation. `workflowmatrix_author.py` is its compiler entrypoint. Approval,
parallel joins/races and nested compensation remain in their separate focused examples.

The [interface matrix](capability_examples/interfacematrix.py) demonstrates explicit HTTP
sources/responses and representations, WebSocket/RPC and schedules; its entrypoint is
`interfacematrix_author.py`. The [interaction matrix](capability_examples/interactionmatrix.py)
shows typed contexts, nested field selections, contextual collect targets, navigation,
metadata and all token kinds; use `interactionmatrix_author.py` as its entrypoint. These are
public authoring/capture consumers; the goal's separate compilation pass records their
compiler results after the final baseline reconciliation.
