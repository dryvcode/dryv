# Python authoring through a collaboration example

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../README.md) before implementing or running anything.

## Current evidence location

The public review phase is complete. The former collaboration directory is now the production
compiler's `tests/consumers` regression workspace, preserving its capability inventory,
independent fixtures and negative typing cases. The public Python consumer is the
`examples/store` project. Historical design proposals below retain their original context; they are
not additional public example projects.

## Status and decision boundary

The reviewed design is implemented in the production `dryv.author` and `dryv.compiler`
packages under the shared native `dryv` namespace. The [public examples](../../../source/plugins/authoring/python/compiler/tests/consumers/README.md)
and [current status](python-consumer-status.md)
record the completed authoring/subprocess-compilation acceptance: every retained entrypoint is
mapped, and all 46 supported example roots capture, decode, resolve, lower and serialize.

The user's current finish line covers public authorability and compilation. Runtime IR semantic
correctness, independent parity, Engine/backend acceptance, installed artifacts and generation
are separate follow-up verification. Existing regressions remain in place. Publishing, pushing
and IR extensions are excluded.

The sections below retain the design chronology and interim findings. Earlier statements about
preview-only implementation, missing coverage or an unchecked compiler pass are historical;
the finite checklist and current status supersede those interim readiness claims. IR improvement
proposals remain proposals requiring separate review, even though the authoring design is implemented.

Examples use production imports and domain-split authored contracts. Supporting changes include
explicit top-level operation input references, fresh snapshot lowering, closed snapshot decoding,
the existing canonical type/facet/path contracts and the 64-level inheritance preflight. The
complete `from dryv.author import dryv` facade shares its implementation with domain imports.

## Goals

Make a realistic project understandable to people and AI tools while preserving one semantic
authority. Improve authoring through explicit names, navigable types, small source modules,
reusable properties, schema-owned facets, and diagnostics that point to user source.
Do not optimize for matching TypeScript syntax or increasing the number of static guarantees
at the expense of readable Python.

The example contains users, workspaces, memberships, task trees and dependency edges; a
read projection and related-data query; policy context, explicit failures, and a transaction.
It deliberately exposes the difference between declaring software meaning and implementing
application behavior.

## Import and declaration design

The prototype supports two import choices backed by the same classes, descriptors, and
lowering rules. The simple facade remains fully supported:

```python
from dryv.author import dryv
```

Domain imports provide PascalCase declaration constructors and narrow configuration modules:

```python
from dryv.author.schema import Field, Schema
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage

TaskId = collaboration.property("TaskId", dryv.property.string.uuid())

@collaboration.schema("Task")
class Task(Schema):
    id = Field(TaskId).system()
    title = Field(Title)
    parent_id = Field(TaskId).nullable()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("tasks"))
```

The intended production paths replace `authoring_preview` with `dryv.author` after example
review. No production domain modules are installed by this proof, and it does not shadow or
modify the installed `dryv.author` package. The Engine still owns the separate `dryv` package.
The author remains dependency-free; the proof carries `py.typed` and standard typecheckers
need no plugin. Installed-wheel typing remains part of later production integration.

Domain modules use singular names (`schema`, `operation`, `store`); actual collections retain
plural names (`Stores`, `.groups(...)`). `schema.helpers` and `operation.helpers` are real
modules. Schema helpers expose `Facets`, `Role`, `Filter`, `Relation`, `relation`, and
`project_field`; operation/group helpers currently expose only `Facets`. The schema namespace
contains owned configuration and attachment helpers. The example directly imports `Field`,
`Relation`, `Schema`, and `relation`; roles and query choices have dedicated enum modules. `sh` and `oh` are ordinary optional local import aliases,
not SDK-defined objects or registries. They contain configuration types, never app state,
declaration constructors such as `Field`, registration functions, transport builders, or unrelated utilities. Imports and
aliases create no semantic defaults or attachment. Use `oh.Facets(http=Http.post(...))` for
operation facets; attaching a facet still requires the explicit `.facets(...)` call.

`Field(Property)` is a genuine generic descriptor constructor. `Operation(...)` is a genuine
class constructor with four typed overloads for absent/present inputs and outputs. Internal
casts only bridge those checked combinations to the existing SDK port wrappers. Both checkers
verify exact inferred types, wrong values, absent ports, and direction. Construct operations
without explicit generic arguments: specialized-self initializer overloads do not consistently
reject contradictory explicit `Operation[...]` specializations in standard checkers. Generic
port parameters describe inferred handles; explicit constructor specialization is not an
advertised guarantee. `App(name)` constructs
a strict public app type with a private SDK subtype so existing subprocess root discovery
continues to work. Neither constructor registers declarations implicitly. `Property.string`
and `Property.integer` build reusable value specifications; `Store`, `Storage`, and `Read` are
also available directly. `bind`, `body`, `respond`, `slot`, `shape`, `column`, and `related`
retain lowercase helper spelling. Schema inheritance still uses ordinary Python classes.

Existing facade names and lowercase factories are retained. In particular `dryv.field`,
`dryv.operation`, `dryv.app`, `dryv.SchemaFacets`, and `dryv.OperationFacets` keep working;
new direct classes are also discoverable as `dryv.App`, `dryv.Group`, `dryv.Http`, `dryv.Project`,
and `dryv.Storage`. This is an import choice, not another contract family or lowering path.
Existing facade-based semantic/typing regressions remain in the proof.

`Http.post`, `Http.get`, and the other supported verbs construct the same HTTP builder as
`dryv.http.post/get/...`. `Http.Status` exposes the standard-library status enum through Dryv;
authors need no additional HTTP import or third-party dependency. `respond(200)` and validated
custom integer statuses remain supported. Status enum values normalize to canonical integers
before subprocess serialization.

A decorator returns the same class with its static type preserved. The explicit registration
name defines canonical identity; filenames, class names, and app names do not silently
rename it. Class members define field names. The class is a declaration and cannot be
instantiated as a database record. A descriptor belongs to one schema; reusable properties
are shared by creating fresh fields. Modifiers copy field configuration.

Keep facets attached to their schema through `@classmethod def facets(cls) -> sh.Facets`.
The method returns `sh.Facets(storage=...)`; storage remains a facet rather than a
schema role or direct schema setting. The separate `relations()` class method returns typed
relationships that lower to field relations, not facets. The example no longer needs a
separate persistence module or setup call.

Evaluate these methods when taking the app snapshot, after registering reachable declarations.
This makes self, forward and cross-module references ordinary handles, using `cls` within
methods. Hooks must return deterministic declarations; they do not execute database work.
Optional facets remain absent on schemas that declare none. Schema role is an explicit
registration option and is not inferred from storage. The Engine requires the entity role
for logical store placement. `facets`, `relations`, and adapter `registration` are reserved
schema method names. A projected schema declares
its own typed source-field members, avoiding fictitious inference of class attributes from
dictionary keys. Single registered schema inheritance maps to canonical `extends`, with
explicit `abstract=True` registration and only local serialized fields. Inherited field
handles bind to the derived reference context without mutating the original descriptor.
Local hooks contribute only local meaning; the Engine resolves inherited fields and storage
rules. Multiple inheritance, field overrides, and unregistered parents are rejected.
Projection modifiers and duplicate selections of one source field are rejected rather than
silently discarded. Richer projection forms remain outside this proof.

## Vocabulary

| Term                | Authoring direction                                                                     | Canonical meaning                                                                              |
| ------------------- | --------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Property            | Use the full name `property`, replacing `prop` during source API migration.             | Reusable value meaning, including constraints and format; existing property registries remain. |
| Schema              | A class declaration of structured data; avoid calling all schemas models or entities.   | Existing Schema; storage and roles are independent facts.                                      |
| Field               | A typed schema member with presence, value, and relationship facts.                     | Existing Schema field.                                                                         |
| Operation           | An explicitly registered contract, distinct from its implementation.                    | Existing inputs, output, failures, access, effects, query/mutation and interface facets.       |
| Read                | A discoverable entrypoint for reusable data selection.                                  | Existing read Query kind.                                                                      |
| Transaction         | An ordered symbolic program, never a Python database transaction.                       | Existing transaction Query kind.                                                               |
| Policy              | A requirement with declared context, evaluated by the application.                      | Existing Policy and operation access requirements.                                             |
| Relation            | Explicit source/target field handles.                                                   | Existing field relation and storage constraints.                                               |
| Feature             | An explicit registration/ownership scope; not an implementation or service.             | Existing feature-owned declarations.                                                           |
| Facet               | Preserve the term visibly: schema `facets()` returns typed `SchemaFacets(storage=...)`. | Existing storage and interface facets, with no competing metadata.                             |
| Optional / nullable | Omission versus a null value; never collapse the two.                                   | Existing optional and nullable facts.                                                          |
| Origin / source     | Source-code locations versus value provenance.                                          | Existing origins and field sources remain separate.                                            |

Names such as `TaskSummary` describe meaning. Controllers, DTOs, ORM entities, output paths,
packs, and deployment connections remain outside authoring.

## Typing contract

Use ordinary Python 3.11 generics, typed field handles, schema-preserving decorators,
and distinct input/output wrappers. No checker-specific plugin or generated source is required.
The positive example uses `assert_type`; the negative fixture is rejected by both mypy
and Pyright, with every expected error line checked and no broad suppressions.

| Guarantee                                                                  | Owner                                                                                                 |
| -------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Unknown field, wrong default/array element, wrong binding value            | Host type checker, with runtime validation as applicable.                                             |
| Input versus output binding                                                | Distinct port types and runtime operation ownership checks.                                           |
| Nullable/list value types                                                  | Generic field modifiers; omission remains a separate presence fact.                                   |
| A field belongs to the intended schema                                     | Runtime ownership checks; a scalar generic alone cannot encode declaration identity.                  |
| Distinct UUID declarations                                                 | Explicit domain declarations; both currently have Python `str` values. No nominal typing claim.       |
| Registration, relation validity, workspace constraints, expression context | Compiler and Engine.                                                                                  |
| Transaction scope, missing inputs, cross-schema bindings                   | Preview construction checks plus Engine validation. Branch/savepoint construction is not yet exposed. |
| Authorization and actual persistence                                       | Application implementation and selected backends; never implied by Python typing.                     |

Symbolic transaction values reject Python boolean conversion. Reads use explicit field
handles and paths; the prototype does not promise that arbitrary dynamic query result
names become Python attributes. User origins survive the adapter and subprocess boundary.

## Predictable defaults and typed references

Stores are user-authored members of a `Stores` class. `store("main")` defines canonical
identity once; references use the authored member. The collection itself adds no canonical
namespace. App composition explicitly attaches collections. One composed store becomes the
app default; several stores need a selected default only when an omitted reference needs it.

Selection is declaration override, nearest group storage facet, then app default. Group
facets use typed `GroupFacets` and `StorageScope`; schema storage remains in `SchemaFacets`.
`reads=True` and `writes=True` explicitly target the effective store. Omitted flags add no
effects. App `access_store()` uses only the app default and remains an explicit access grant.
Defaults never infer persistence, entity role, providers, policy evaluation, participation,
or stronger isolation. Names and declaration order are never default selectors.

Resolve against the completed graph during snapshot capture. A scoped `ContextVar` supplies
an explicit resolution object while the existing SDK serializer invokes `to_state`; it is
restored in `finally`, contains no persistent registry, and is not application execution state.
Transactions build fresh canonical state after store resolution without placeholder pointers.
Project composition diagnoses shared groups interpreted with incompatible app defaults.
Snapshots preserve identities and detach mutable values; collecting entries remains read-only.

`Context` classes contain typed scalar/schema slots. Policies and expressions retain their
context types. Explicit `Environment.field(slot)` and schema `field(...)` access replace
string paths, while `FieldBinding` and `ContextBinding` prevent mixing call/result inputs
with guard contexts. Context classes create no new schemas and do not evaluate authorization.

Read `Shape` classes declare columns and related shapes. They lower directly to existing query
selections. Simple reads use field-handle selections. No arbitrary dictionaries infer Python
attributes; no runtime row class is fabricated. Ownership and recursive shapes are checked.
Contexts, store collections, and shapes support direct subclasses only in this proof.

Enums preserve canonical values for schema roles, string filters, isolation and participation.
HTTP methods instead use `http.post(path)` and the other one-word verb factories, as requested.
Input sources and output responses remain explicit. `HTTPStatus` and validated integers are
both accepted and normalized before subprocess encoding. Body/response defaults remain JSON.
Attached HTTP builders are frozen. Registration, provision, access, and facets remain separate.

Compared with the pre-default example, all concrete entity store assignments are unchanged.
The structural digest changes from `983a4cff…` to `4ebfab1b…` because store assignment moved
from schemas to the group facet. Full semantic digests match when only that placement is
normalized. Independent SDK fixtures validate equivalent default-based declarations without
normalization, including context guards, related reads and transactional calls.

## Public API review matrix

| Registered value declaration | Canonical destination                          | Checks and evidence                                                                                                                   |
| ---------------------------- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `Calculation`                | Expression registry, consumed as a typed value | Direct expression registration without fabricated output references; spatial generated-column parity and source ownership regressions |

| Union declaration | Canonical destination                | Checks and evidence                                                                                                                                     |
| ----------------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Variant`         | Explicit named union property member | Registered property/schema references and distinct names; dynamic arities make no inferred member promises; independent TypeScript union/generic parity |

| Intrinsic value contracts                                                                                                                                | Canonical destination                                                      | Guarantees and evidence                                                                                                                      |
| -------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `GeometryKind`, `GeometryAxes`, `GeometryValue`, `Point`, `LineString`, `Polygon`, `MultiPoint`, `MultiLineString`, `MultiPolygon`, `GeometryCollection` | Existing geometry field shape and explicit coordinate-system configuration | Named GeoJSON structures; Engine/downstream systems check semantic geometry constraints. Intrinsic fields and independent TypeScript parity. |

| Additional declaration | Owner / destination        | Defaults and evidence                                                                       |
| ---------------------- | -------------------------- | ------------------------------------------------------------------------------------------- |
| `Feature`              | Author / feature ownership | Returned by Group.feature; explicit owned registration and failure defaults; feature parity |

Every facade export is listed below; a regression test enforces coverage. New methods must
update the owning row and relevant evidence. `.raw` objects and inherited SDK infrastructure
remain adapter internals; the strict public app contract exposes the reviewed store interfaces.

| Public API                                                                                                                                                               | Owner and canonical lowering                             | Defaults and checks                                                                                                                | Regression evidence                                                                                  |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `ArrayOutput`                                                                                                                                                            | Author → Operation.output.array                          | Explicit `array=True`; scalar/schema element types survive HTTP, events, calls and transactions; no item attributes inferred       | Independent TypeScript operation and transaction array parity                                        |
| `PolicyValue`, `ParameterBinding`                                                                                                                                        | Author → explicit read parameter sources                 | `Policy.field` checks context ownership; `bind` preserves source types; operation checks parameter completeness and port ownership | Independent TypeScript read-binding parity and negative consumer cases                               |
| `Member`                                                                                                                                                                 | Author → property enum member metadata                   | Explicit Python enum member, title and description; duplicate/foreign members fail                                                 | Independent TypeScript enum parity and consumer typing                                               |
| `FilterSet`                                                                                                                                                              | Author → field query filter expansion                    | `ALL` requests only capabilities supported by the actual target; no default filter                                                 | Independent TypeScript numeric, boolean, nullable string and prefix regressions                      |
| `Invariant`                                                                                                                                                              | Author → schema.invariants                               | Explicit named boolean expression; local hook evaluated once per snapshot                                                          | Independent TypeScript, subprocess and fresh-snapshot regression                                     |
| `Explanation`                                                                                                                                                            | Author metadata → existing explanation records           | Explicit kind and text; metadata does not supply behavior                                                                          | Independent TypeScript/subprocess metadata parity                                                    |
| `AuthoringError`                                                                                                                                                         | Author construction diagnostic; no canonical declaration | Invalid declarations fail before lowering; no fallback meaning                                                                     | Public API identity and deliberately invalid declarations                                            |
| `Response`                                                                                                                                                               | Author / HTTP response mapping                           | Construct through `respond`; typed status inspection, serialized state remains private                                             | HTTP constructor rejection and transport parity regressions                                          |
| `property`, `Property`; group.property                                                                                                                                   | Author → Property                                        | Explicit names, no injected length; generic values, UUIDs remain strings                                                           | Positive/negative typing and independent parity                                                      |
| `Schema`, `field`, `Field`, `SchemaRole`; group.schema                                                                                                                   | Author → Schema, fields, extends                         | Explicit role/storage; inherited fields implicit; no redefinition or descriptor reuse                                              | Inheritance, source origins, typing and Engine diagnostics                                           |
| `project_field`; group.projection                                                                                                                                        | Author → Schema.projection                               | Explicit source fields; reject discarded modifiers and duplicate source aliases                                                    | Projection parity and runtime diagnostics                                                            |
| `Array`, `Selection`, `Source`, `SchemaFacets`, `storage`, `relation`, `Relation`                                                                                        | Author → schema storage facet and field relations        | Optional local store override; explicit table/constraint names; no inherited hook replay                                           | Ownership, forward refs, absent/changed facets and relations; Engine references and join regressions |
| `Stores`, `Store`, `store`, `GroupFacets`, `StorageScope`                                                                                                                | Author → existing root stores/group storage facets       | Typed authored identity; sole/default selection; no automatic persistence or access                                                | Zero/one/many stores, nesting, uncomposed references, conflicts and order                            |
| `group`; group.feature, parent, operation, feature.operation                                                                                                             | Author → explicit Group/Feature ownership                | Singular registration, explicit parent; no name prefixes or providers                                                              | Collisions, nested defaults and feature HTTP parity                                                  |
| `operation`, `Operation`, `InputPort`, `InputField`, `OutputPort`, `Participation`                                                                                       | Author → operation ports, effects/access/query           | Absent ports None; reads/writes false; participation forbidden; explicit typed targets                                             | Both typing fixtures, absent calls, effects and parity                                               |
| `OperationFacets`, `http`, `body`, `path`, `query`, `header`, `respond`                                                                                                  | Author → Operation.facets.http                           | Verb factories, explicit mappings/status; JSON; single owner and frozen attachment                                                 | All verbs, port direction, custom statuses, scalar mappings and subprocess                           |
| `read`, `ReadHandle`, `Shape`, `Column`, `Related`, `shape`, `column`, `related`                                                                                         | Author → existing read Query/select                      | Explicit source/output names; no extra schemas; no recursive shapes or descriptor reuse                                            | Nested read parity, source ownership, typed shape members                                            |
| `Context`, `ScalarSlot`, `ObjectSlot`, `slot`, `Environment`, `Expr`, `ObjectExpr`, `expression`, `Expression`                                                           | Author → existing context references and expressions     | Class members name contexts; typed scalar/schema access; no Python truthiness                                                      | Slot ownership, context guards, typed consumers and parity                                           |
| `Policy`, `Failure`; group.policy, group.failure                                                                                                                         | Author → Policy.context and Failure                      | Explicit context class and failure code; application evaluates policy                                                              | Policy ownership/property identity, wrong-kind typing and Engine checks                              |
| `Transaction`, `TransactionHandle`, `Construction`, `Value`, `ObjectValue`, `FieldBinding`, `ContextBinding`, `bind`, `result`, `Result`, `Isolation`; group.transaction | Author → transaction Query, steps, paths, result         | Store deferred to capture; isolation unspecified; schemas required; scopes and complete typed bindings                             | Deferred capture/failure recovery, context binding kinds, subprocess and parity                      |
| `Filter`                                                                                                                                                                 | Author → existing field query operators                  | String-domain operators only; no widened numeric capabilities                                                                      | Query-domain and enum negative typing                                                                |
| `App`, `Group`, `Project`, `Http`, `Storage`, `app`, `project`; app.groups, stores, provides, access_store, snapshot, project.apps                                       | Author → Application/Store and existing AuthorState      | Explicit composition/provision/access; graph-local defaults; read true/write false when access called                              | Shared-group conflicts, app isolation, origin/repeat/reorder checks and full capture                 |

The completion review below distinguishes implemented examples, unfinished variants and existing
contract restrictions. Read-shape inheritance and installed-wheel typing remain outside this proof. Canonical transaction queries still require
schemas for input and output; absent operation ports do not change that contract.

| `App`, `Assignment`, `Bound`, `Column`, `Context`, `ContextBinding`, `Daily`, `DatabaseFailure`, `Environment`, `Expr`, `Expression`, `Failure`, `FailureProfile`, `Field`, `FieldBinding`, `Group`, `GroupFacets`, `Http`, `HttpFailure`, `Input`, `InputField`, `InputPort`, `Interval`, `Isolation`, `Mutation`, `MutationField`, `ObjectExpr`, `ObjectSlot`, `ObjectValue`, `Operation`, `OperationFacets`, `OperationRole`, `OutputPort`, `Participation`, `Partition`, `Partitioning`, `Policy`, `Project`, `Projection`, `ProjectionPurpose`, `ProjectionSchema`, `Property`, `ReadHandle`, `Related`, `Relation`, `Representation`, `Resolver`, `ResponseHeader`, `Result`, `Rpc`, `ScalarSlot`, `Schedule`, `Schema`, `SchemaFacets`, `SchemaRole`, `PolicyRole`, `Series`, `Shape`, `Storage`, `StorageScope`, `Store`, `Stores`, `Filter`, `Transaction`, `TransactionHandle`, `Value`, `WebSocket`, `app`, `assign`, `bind`, `body`, `bytes_`, `column`, `cookie`, `csv`, `current_instant`, `database_failure`, `default_assignment`, `event_stream`, `expression`, `failure_profile`, `field`, `form`, `from_input`, `from_policy`, `generated_uuid`, `group`, `header`, `http`, `increment`, `json`, `literal_assignment`, `map_failure`, `multipart`, `mutation`, `operation`, `path`, `project`, `project_field`, `property`, `query`, `query_object`, `read`, `related`, `relation`, `representation`, `respond`, `response_header`, `result`, `shape`, `slot`, `storage`, `store`, `text`, `xml` | Review prototype author contracts → existing canonical definitions, facets and composition | Explicit projection purpose; no implicit effects or access; typed handles; snapshot-local lowering | Expanded capability and coordinated parity tests; remaining coverage is tracked below |
| `Emission`, `EmissionBinding`, `EmissionValue`, `Event` | Author event declarations → canonical events and emissions | Explicit payloads/listeners; typed values and operation ownership; no handler execution | Independent event IR parity and ownership regressions |
| `ValueOutput` | Author → single canonical property output | Preserves property value type; no synthesized schema or output field path | Scalar output parity and typing tests |

| `Argument`, `Arguments`, `Call`, `Collect`, `Composite`, `Computation`, `ObjectComputation`, `Computed`, `ObjectComputed`, `FlowValue`, `Fork`, `Generic`, `Invoke`, `Join`, `Mode`, `Nested`, `Order`, `Parameter`, `Parameters`, `Part`, `Port`, `Ports`, `Predicate`, `Present`, `Presentation`, `QueryValue`, `Row`, `Step`, `Surface`, `Theme`, `Token`, `Tokens`, `Type`, `TypeParameter`, `View`, `ViewValue`, `Wait`, `Workflow`, `computed`, `count`, `reverse` | Author → existing type expressions, read queries, workflows, views, themes and application configuration | No inferred access/effects; typed callback scope, directional ports, token kinds and registration reachability; see completion review below | the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`, positive/negative typing, real subprocess and independent Python/TypeScript parity |

| `Color`, `Dimension`, `Duration`, `Easing`, `Font`, `Number`, `Read`, `Shadow`, `Weight` | Author → typed token kinds and existing read queries | Same contracts through facade and domain imports; no additional canonical declarations for marker kinds | Import identity and completion typing tests |

| `Change`, `HookBinding` | Author → storage hook current/previous/change-id inputs | Explicit event/timing/coverage and operation; typed input bindings and source ownership; no inferred effects or implementation | Independent official Python hook digest; wrong-owner and unavailable-row diagnostics |

| `AppFacets`, `HttpScope` | Author / existing application and group scope facets | Explicit absolute HTTP root; no access, policy, provision or port changes; store default lowering preserves HTTP | Scope facet unit regressions and composition matrix |

| `Surface`, `View`, `Part`, `Theme`, `Present`, `Collect` | Author → existing interaction metadata and path contracts | Tags/explanations remain explicit metadata; nested selections and collect target prefixes use owned field handles; context-source subpaths remain unsupported | Interaction metadata/nested path regressions, focused interaction matrix and marked-invalid typing |

## Storage identity, defaults and multilevel inheritance

The reviewed source syntax is now `.identity(*fields)`, unchanged `.unique(*fields)`, and
`.same(name, through=field, match=(...))`. Existing `primary_key` and `same_as` spellings
remain facade-compatible methods delegating to the same implementation. No `.pk`, `.key`
namespace or `.primary(key=...)` alternatives were added. Canonical `primary_key` and
`same-as` remain unchanged; storage identity is narrower than software entity identity and
does not establish a new backend-neutral identity contract.

An explicit local identity or an inherited identity takes precedence. Otherwise, a concrete
schema with a local named storage facet selects an existing required, non-null scalar property
field named exactly `id` or `_id`. Two eligible fields produce an ambiguity diagnostic;
no eligible field leaves identity unspecified. No new identity field or value is fabricated.
Nullable, optional, array, non-property, abstract and non-stored cases do not trigger this
selection. Inherited eligible fields may supply the concrete leaf's identity. Existing
inherited identities remain implicit rather than copied onto descendants. Consumers requiring
an identity are responsible for diagnosing an unspecified one.

Lowering first evaluates every reachable schema's local hooks exactly once into fresh states.
A second pass in ancestry order completes identity defaults and checks self-match relation
meaning using effective fields. It never calls hooks again or mutates registered field specs,
raw storage builders or earlier snapshots. This preserves repeated captures, failure recovery,
shared groups, and declaration-order independence. Inferred `primary_key` appears explicitly
in emitted canonical IR; raw IR and other SDKs do not automatically adopt Python defaults.

`same` requires its through field to resolve to a declared self relation and its target/match
fields to resolve on the effective schema. Wrong declaration kinds fail both Python checkers;
self targeting, ownership and registration reachability remain capture/compiler checks.
This is stronger than the earlier prototype's cross-schema-only check. Constraint names
remain explicit strings with runtime validation, not enum members.

The collaboration demonstrates a three-level registered chain across modules:

- TaskBase contributes an explicit identity and its id field.
- WorkspaceTask contributes a workspace field, its relation and a unique composite key.
- Task contributes its table, additional fields, self-match, cross-schema reference and tree rule.

Only local declarations serialize at each level. The workspace relation moved to the schema
owning its field instead of being redeclared on the leaf. Its hook resolves Workspace through
a late module import after registration, without replaying inherited hooks. Typed derived
handles keep their derived context and leave ancestor descriptors intact. Ordinary non-stored
schemas can inherit too; concrete stored schemas remain terminal. No changes relax existing
field/key override or abstract-storage restrictions.

The author and Engine use the same **64 authored-level** boundary (root and leaf included;
framework Schema excluded). Engine preflight walks the canonical inheritance graph iteratively
before any recursive definition/interaction/orchestration validation. Cycles and missing
parents return existing graph diagnostic codes; excessive depth returns
`ir.schema.inheritance_depth_exceeded`. Invalid graphs stop at this phase so later traversal
cannot recurse over them. The 65th level is rejected during Python registration; all other IR
producers are protected at the Engine boundary. This intentionally rejects previously unchecked
over-deep inputs while preserving valid in-bound declarations. Limits on other semantic graph
kinds are not implemented by this change.

Evidence: identity eligibility/ambiguity/precedence, inherited candidates, absent storage,
no generated values or access, reused facets, snapshot isolation, failed-capture recovery,
local hook counts, same validation, derived typing, real subprocess capture, explicit
TypeScript parity and Engine tests at depths 64/65/1500. Effective concrete fields, keys,
indexes and constraints match the preceding collaboration. The new abstract declaration
changes the structural digest from `b88a8df5…` to `fe651c73…`; this is not claimed as full IR
digest equivalence. Independently authored equivalent deep/default-based declarations do
have matching digests.

## Naming audit

Public domain namespaces use singular concepts: `schema.role`, `query.filter`, `http.status`,
`operation.participation`, and `transaction.isolation`. The direct constant imports and the
corresponding module imports both use these paths. There are no plural aliases for the
new enum modules. Existing enum classes and the simple facade remain available.

| Remaining plural                                               | Why it stays                                              |
| -------------------------------------------------------------- | --------------------------------------------------------- |
| `Stores`                                                       | A collection of authored store declarations               |
| `Facets`, `.facets(...)`, `.effects(...)`                      | A batch of separate capabilities or effect declarations   |
| `helpers`                                                      | A module grouping schema/operation/group helper contracts |
| `.groups(...)`, `.stores(...)`, `.apps(...)`, `.failures(...)` | Methods accepting collections of declarations             |
| `.relations()`                                                 | A hook returning multiple field relations                 |
| `models.py`, `values.py`, `ports.py`, `stores.py`              | Example modules containing multiple declarations          |

`requires`, `provides`, and `references` are verbs, not plural domain names. Private adapter
modules such as `operations.py` and `transactions.py` group implementations; they are not the
new public import namespaces and have not been renamed just to match suffix spelling.

## Correct workspace reference contracts

Cross-schema `same_as` in the initial example was incorrect. Canonical `same-as` applies to
self relations. The current Engine validator does not reject all cross-schema misuse; a
successful IR validation therefore did not establish the advertised workspace guarantee.
Independent Engine regression tests reproduced missing workspace predicates in relation
joins and dependency foreign keys pointing to the dependency table itself.

The example now uses composite `references` for both dependency endpoints and the assignee:

```python
Storage("task_dependencies").references(
    "TaskWorkspace",
    fields=(cls.task_id, cls.workspace_id),
    target=(Task.id, Task.workspace_id),
)
```

The target schema is obtained from target-field ownership. Local fields must have one owner;
target fields must belong to one registered, reachable schema. The non-empty tuple lengths
must match and neither tuple can repeat fields. This author helper lowers directly to existing
`SchemaStorageConstraint(kind="references", fields=..., target=..., target_fields=...)`.
No IR extension is required. Per-position generic property compatibility remains a compiler/
Engine concern rather than an advertised static Python guarantee. Relations remain separate
field declarations; adding a constraint does not create a relation or authorize an operation.

Task and Membership explicitly add unique `(id, workspace_id)` keys. ParentWorkspace retains
`same-as` because it is a self relation. The prototype rejects a local cross-schema relation
used with `same_as`, with a diagnostic directing authors to `references`. It does not change
Engine validation for arbitrary IR submitted outside the prototype.

Evidence includes real subprocess compilation, Engine relation-path joins, foreign-key targets,
nullable assignees, field ownership/arity/duplicate/reachability checks, retry after failed
capture, and semantic digest equality against independent existing Python and TypeScript
reference declarations. PostgreSQL snapshot checks provide explicit physical namespaces and
exclude `acyclic`, whose migration mapping is separately unsupported. This does not claim
that the complete collaboration model can generate executable constraint enforcement or that
a database was exercised.

This semantic correction intentionally changes the collaboration digest from `4ebfab1b…` to
`b88a8df5…`; it adds explicit target keys and correct composite references. Earlier claims of
unchanged digests apply to syntax/import changes, not this correction.

## Enum namespaces and field projections

Direct value imports are the example default. These export the original enum members;
standard mypy and Pyright still reject strings, unknown member names, and wrong-domain enums.
Namespace imports remain available:

```python
from dryv.author.schema.role import ENTITY
from dryv.author.query.filter import CONTAINS, EQUAL
from dryv.author.operation.participation import PARTICIPANT
from dryv.author.transaction.isolation import SERIALIZABLE
from dryv.author.http.status import OK

from dryv.author.schema import role
from dryv.author.query import filter
from dryv.author.operation import participation
from dryv.author.transaction import isolation
from dryv.author.http import status
```

Owning modules expose their choices explicitly: schema roles, field query filters, operation
participation, transaction isolation, and HTTP status. `query.filter` currently exports only
the supported string operators; no new query capabilities are introduced. HTTP status exports
use Python 3.11 names with the original standard-library enum identity; arbitrary validated
integer response codes remain accepted. Different enum modules may contain the same word,
such as `FORBIDDEN`; import the namespace or use a local alias when both are needed.

```python
@collaboration.projection("TaskSummary", source=Task, purpose=READ)
class TaskSummary(Schema):
    id = Field.project(Task.id)
    title = Field.project(Task.title)
```

`Field.project(source)` is a generic static method returning a fresh descriptor with the
source field's value type, nullability, and metadata. The schema projection decorator still
owns the overall projection and validates source ownership. Selection does not register
properties or infer identities. Projection-local optionality, nullability and cardinality are supported. Source-only field
modifiers remain rejected, and source/alias checks remain enforced. The existing `project_field` helper delegates to the same method.
Existing direct exports, enum classes, helper names, and the simple `dryv` facade remain
supported import choices. None of these new spellings change defaults or Runtime IR.

## Domain import review matrix

| Complete field-filter namespace                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Canonical destination                   | Checks                                                                                                                                                  |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `query.Selection`, `query.select`, `query.select.DEFAULT`, `query.select.OPTIONAL`, `query.select.NEVER`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Author / existing field query selection | Explicit selection does not change optionality, sensitivity, access or persistence; default omission remains unspecified                                |
| `query.Filter`, `query.filter.EQUAL`, `query.filter.NOT_EQUAL`, `query.filter.IN`, `query.filter.NOT_IN`, `query.filter.CONTAINS`, `query.filter.PREFIX`, `query.filter.ENDS_WITH`, `query.filter.GREATER_THAN`, `query.filter.GREATER_THAN_OR_EQUAL`, `query.filter.LESS_THAN`, `query.filter.LESS_THAN_OR_EQUAL`, `query.filter.BETWEEN`, `query.filter.BEFORE`, `query.filter.AFTER`, `query.filter.IS_NULL`, `query.filter.IS_NOT_NULL`, `query.filter.EXISTS`, `query.filter.NOT_EXISTS`, `query.filter.CONTAINS_ANY`, `query.filter.CONTAINS_ALL`, `query.filter.IS_EMPTY`, `query.filter.IS_NOT_EMPTY` | Existing field query filter vocabulary  | Literal enum subsets preserve field types; compiler checks canonical domain, ordered flags, optionality and nullability; all-operator TypeScript parity |

| Policy role namespace                                                                                                                                                  | Canonical destination | Checks                                                                                                  |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- | ------------------------------------------------------------------------------------------------------- |
| `policy.PolicyRole`, `policy.role`, `policy.role.AUTHENTICATION`, `policy.role.AUTHORIZATION`, `policy.role.OWNERSHIP`, `policy.role.RATE`, `policy.role.FEATURE_FLAG` | Existing Policy.role  | Closed enum and validated role; no access/implementation inferred; independent behavior metadata parity |

| Value computation export                          | Canonical destination       | Validation                                                                                                                |
| ------------------------------------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `expression.Calculation`, `expression.expression` | Registered expression value | Distinct from boolean rules and contextual read/transaction computations; sources retain author ownership through capture |

| Union exports      | Canonical destination                | Validation                                                                      |
| ------------------ | ------------------------------------ | ------------------------------------------------------------------------------- |
| `property.Variant` | Discriminated union member reference | Explicit names, typed property/schema inputs, no extra declaration registration |

`schema.geometry.*` is the closed namespace of geometry kind/axes enum values and named GeoJSON value contracts. `Field.geometry` requires explicit kind and SRID; XY axes and non-geography preserve existing defaults. Geometry values do not promise statically checked ring closure or coordinate-system validity. Independent intrinsic-field parity verifies canonical lowering.

| Production domain exports                                                                                                                                                           | Canonical destination                                        | Checks and evidence                                                                                  |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| `feature.Feature`, `project.Project`                                                                                                                                                | Feature ownership and application composition                | Explicit registrations; feature and coordinated parity regressions                                   |
| `expression.Expression`, `expression.Computation`, `expression.ObjectComputation`, `read.Computed`, `read.ObjectComputed`, `policy.Policy`, `policy.PolicyValue`, `failure.Failure` | Distinct rule, value, authorization and failure declarations | Context/value typing, ownership and independent behavior regressions; no executable policy inference |
| `change.Change`, `change.HookBinding`                                                                                                                                               | Storage hook change sources                                  | Typed values and directional bindings; hook ownership parity                                         |
| `projection.Projection`, `projection.ProjectionSchema`                                                                                                                              | Purpose-driven projection schemas                            | Explicit selection and usage, no inferred dynamic members; projection parity                         |

| Additional production support contracts                                                                  | Owner and canonical destination             | Checks                                                                                                         |
| -------------------------------------------------------------------------------------------------------- | ------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `operation.ArrayOutput`                                                                                  | Author → operation output array             | Directional handle with typed element values; no placeholder schemas                                           |
| `query.ParameterBinding`                                                                                 | Author → operation query parameters         | Construct through `bind`; reject duplicate, missing and foreign targets; no access/effects inferred            |
| `property.Member`                                                                                        | Author → enum member metadata               | Preserves the declared enum type; no executable records                                                        |
| `query.filter.ALL`                                                                                       | Author → canonical field query capabilities | Explicit wildcard; compiler expands against value type and field usage                                         |
| `schema.Invariant`                                                                                       | Author → schema.invariants                  | Local explicit boolean rules; Engine checks value-context paths                                                |
| `http.Response`                                                                                          | Author / explicit HTTP output mapping       | Factory construction, typed status inspection; state is private                                                |
| `transaction.Construction`                                                                               | Author → transaction object value           | Opaque typed binding from `Transaction.object`; class identity, complete members, scope and Engine constraints |
| `transaction.ObjectValue`, `transaction.Value`, `transaction.ContextBinding`, `transaction.FieldBinding` | Author / transaction symbols and bindings   | Same contracts as the facade; value types, scope, direction and ownership checks                               |

Every exported name in the domain modules is covered here. Schema helper exports are limited to schema-owned configuration, relations, and projection
helpers; operation/group helpers currently export only `Facets`. Declaration constructors
remain direct imports. Existing direct exports are retained as another import choice. Existing
facade names above stay supported. Regression evidence is in `tests/public_api/test_import_style.py`,
the valid/marked-invalid typing fixtures, unchanged facade regressions, independent SDK parity,
and real subprocess/Engine validation. No defaults or canonical destinations change. HTTP status exports are audited as the
closed set of standard-library enum members using runtime identity/completeness checks;
`http.status.*` below denotes those constants, not arbitrary helpers.

| Public API                                                                                                                                                                                                                                                                                                                         | Owner / canonical destination                             | Defaults and validation                                                                                                                              |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `schema.Schema`, `schema.Field`, `schema.Source`, `schema.project_field`, `schema.Relation`, `schema.relation`, `schema.SchemaRole`, `schema.role`, `schema.helpers`, `schema.helpers.Array`, `schema.helpers.Facets`, `schema.helpers.Role`, `schema.helpers.Relation`, `schema.helpers.relation`, `schema.helpers.project_field` | Author / schema fields, projection, relations, facets     | Same descriptors, local hooks, ownership, inheritance, nullability and role rules as facade                                                          |
| `operation.Operation`, `operation.InputField`, `operation.InputPort`, `operation.OutputPort`, `operation.Participation`, `operation.participation`, `operation.helpers`, `operation.helpers.Facets`                                                                                                                                | Author / operation contracts, ports, effects, HTTP facets | Four constructor overloads, absent ports stay None, forbidden participation, explicit attachment                                                     |
| `app.App`, `app.Project`, `group.Group`, `group.helpers`, `group.helpers.Facets`                                                                                                                                                                                                                                                   | Author / applications, groups, scope facets               | Explicit registration/composition, SDK root discovery, snapshot-local store resolution                                                               |
| `store.Store`, `store.Stores`, `storage.Storage`, `storage.StorageScope`                                                                                                                                                                                                                                                           | Author / stores, schema storage and group scope facets    | Actual collection plural, authored identities, no inferred storage or access                                                                         |
| `property.Property`                                                                                                                                                                                                                                                                                                                | Author / property                                         | Same typed handles; string/UUID and integer specs; no implicit registration                                                                          |
| `http.Http`, `http.body`, `http.path`, `http.query`, `http.header`, `http.respond`, `http.status`                                                                                                                                                                                                                                  | Author / operation HTTP facet                             | Same builder class and explicit mappings, JSON default, validated status integers, direction/ownership checks                                        |
| `context.Context`, `context.Environment`, `context.slot`, `context.expression`                                                                                                                                                                                                                                                     | Author / policy and expression context                    | Same generic slots and symbolic scope; no canonical schema or executable policy                                                                      |
| `read.Read`, `read.Shape`, `read.shape`, `read.column`, `read.related`                                                                                                                                                                                                                                                             | Author / read selection                                   | Same typed source checks and nested shapes; no inferred records                                                                                      |
| `transaction.Transaction`, `transaction.Result`, `transaction.bind`, `transaction.result`, `transaction.Isolation`, `transaction.isolation`                                                                                                                                                                                        | Author / transaction query                                | Same field/context distinctions, scope and completeness checks, unspecified isolation preserved                                                      |
| `schema.role.ENTITY`, `schema.role.VALUE`, `schema.role.REQUEST`, `schema.role.RESPONSE`, `schema.role.COMMAND`, `schema.role.QUERY`, `schema.role.FILTER`, `schema.role.EVENT`, `schema.role.VIEW_MODEL`, `schema.role.CONFIG`                                                                                                    | Author / existing schema role                             | Original SchemaRole members, explicit role only; no role inference                                                                                   |
| `query.filter`, `query.filter.EQUAL`, `query.filter.CONTAINS`, `query.filter.PREFIX`                                                                                                                                                                                                                                               | Author / existing field query filters                     | Original Filter members, string-domain typing only                                                                                                   |
| `operation.participation.PARTICIPANT`, `operation.participation.FORBIDDEN`                                                                                                                                                                                                                                                         | Author / operation effects.transaction                    | Original Participation members; omission still forbidden                                                                                             |
| `transaction.isolation.READ_COMMITTED`, `transaction.isolation.REPEATABLE_READ`, `transaction.isolation.SERIALIZABLE`, `transaction.isolation.SNAPSHOT`                                                                                                                                                                            | Author / transaction isolation                            | Original Isolation members; omission still unspecified                                                                                               |
| `http.status.*`                                                                                                                                                                                                                                                                                                                    | Author / HTTP response and failure statuses               | Original HTTPStatus members, normalized to integers at existing serialization boundary                                                               |
| `Storage.identity`, `Storage.primary_key`                                                                                                                                                                                                                                                                                          | Author / existing storage primary_key                     | Explicit or inherited identity first; exact id/_id fallback for concrete named storage; ambiguity error; no value generation; old spelling delegates |
| `Storage.references`                                                                                                                                                                                                                                                                                                               | Author / existing schema storage references               | Explicit field tuples, common target owner, reachability, arity and duplicate checks; independent Engine joins/FKs and Python/TypeScript parity      |
| `Storage.same`, `Storage.same_as`                                                                                                                                                                                                                                                                                                  | Author / self-relation storage constraint                 | Declared self relation and resolving match/target fields required; old spelling delegates; parent self relation retained                             |
| `Field.project`                                                                                                                                                                                                                                                                                                                    | Author / existing schema projection field selection       | Generic source type and nullability, fresh descriptor, source ownership and modifier checks                                                          |

The collaboration source compiled before/after the import and constructor change has the
same full semantic IR digest (no normalization). This differs from the earlier store-default
change, whose placement-only structural difference is documented above. Source-line positions
change with imports; origins continue to point into user modules. Facade and direct-import
independent declarations also have equal digests, and the existing TypeScript parity remains.

| `schema.Field`, `schema.Projection`, `schema.ProjectionSchema`, `schema.Relation`, `schema.Resolver`, `schema.Schema`, `schema.SchemaRole`, `schema.helpers`, `schema.project_field`, `schema.purpose`, `schema.relation`, `schema.role` | Author → existing schema contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `schema.purpose.CREATE`, `schema.purpose.CUSTOM`, `schema.purpose.EDIT`, `schema.purpose.QUERY`, `schema.purpose.READ` | Author → existing schema contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `operation.Input`, `operation.InputField`, `operation.InputPort`, `operation.Operation`, `operation.Output`, `operation.OutputPort`, `operation.Participation`, `operation.helpers`, `operation.participation`, `operation.role` | Author → existing operation contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `operation.role.ACTION`, `operation.role.CREATE`, `operation.role.DELETE`, `operation.role.DETAIL`, `operation.role.LIST`, `operation.role.SEARCH`, `operation.role.TRANSFORM`, `operation.role.UPDATE`, `operation.role.VALIDATE` | Author → existing operation contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `group.helpers.Facets`, `group.helpers.Storage` | Author → existing group contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `http.Http`, `http.Representation`, `http.ResponseHeader`, `http.body`, `http.bytes_`, `http.cookie`, `http.csv`, `http.event_stream`, `http.form`, `http.header`, `http.json`, `http.multipart`, `http.path`, `http.query`, `http.query_object`, `http.representation`, `http.respond`, `http.response_header`, `http.status`, `http.text`, `http.xml` | Author → existing http contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `mutation.Assignment`, `mutation.DatabaseFailure`, `mutation.FailureProfile`, `mutation.HttpFailure`, `mutation.Mutation`, `mutation.MutationField`, `mutation.assign`, `mutation.current_instant`, `mutation.database_failure`, `mutation.default_assignment`, `mutation.from_input`, `mutation.from_policy`, `mutation.generated_uuid`, `mutation.increment`, `mutation.literal_assignment`, `mutation.map_failure` | Author → existing mutation contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `partition.Bound`, `partition.Partition`, `partition.Partitioning`, `partition.Series` | Author → existing partition contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `websocket.WebSocket` | Author → existing websocket contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `rpc.Rpc` | Author → existing rpc contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `schedule.Daily`, `schedule.Interval`, `schedule.Schedule` | Author → existing schedule contracts | No declaration inferred by import; explicit handles and canonical validation | Expanded examples and regression suites |
| `event.Emission`, `event.EmissionBinding`, `event.EmissionValue`, `event.Event` | Author → existing domain contracts | Explicit declarations and typed ownership | Expanded parity/typing tests |
| `operation.ValueOutput` | Author → single canonical property output | Explicit property reference; output direction retained | Scalar output parity and typing tests |

| `property.Composite` | Author → existing canonical property contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `query.Argument`, `query.Arguments`, `query.Order`, `query.Parameter`, `query.Parameters`, `query.Predicate`, `query.QueryValue`, `query.Row` | Author → existing canonical query contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `read.computed`, `read.count`, `read.reverse` | Author → existing canonical read contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `workflow.Call`, `workflow.FlowValue`, `workflow.Fork`, `workflow.Join`, `workflow.Nested`, `workflow.Port`, `workflow.Ports`, `workflow.Step`, `workflow.Wait`, `workflow.Workflow` | Author → existing canonical workflow contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `theme.Color`, `theme.Dimension`, `theme.Duration`, `theme.Easing`, `theme.Font`, `theme.Mode`, `theme.Number`, `theme.Shadow`, `theme.Theme`, `theme.Token`, `theme.Tokens`, `theme.Weight` | Author → existing canonical theme contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `interaction.Collect`, `interaction.Invoke`, `interaction.Part`, `interaction.Present`, `interaction.Presentation`, `interaction.Surface`, `interaction.View`, `interaction.ViewValue` | Author → existing canonical interaction contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `type.Generic`, `type.Parameter`, `type.Type` | Author → existing canonical type contracts | Explicit typed declarations; adapter state is not authoring input; ownership and canonical validation remain separate | Completion examples and the domain parity suites under `tests/schemas/`, `tests/behavior/` and `tests/ownership/`; both typing checkers |

| `storage.Change`, `storage.HookBinding`, `storage.bind` | Author → existing storage hook bindings | Same bind function as facade; fields and operation input values retain types | Hook parity and ownership regression |

| `app.Facets`, `http.Scope` | Author / scope configuration | Identical facade contracts; absolute roots; HTTP and storage configuration remain independent | Scope facet unit tests and typed composition example |

| `property.Normalize` | Author → text normalization metadata | Explicit trim declaration, no executable validator; `normalize(None)` clears it | Subprocess, Engine shape and bounded pack-context tests |

## Current IR findings and proposals for review

### Identity vocabulary: proposal only, current primary_key retained

Implemented source spelling: `Storage.identity(...)` lowers to the current canonical field:

```json
{ "storage": { "primary_key": ["id"] } }
```

A separately reviewed in-place vocabulary proposal could use:

```json
{ "storage": { "identity": ["id"] } }
```

This rename alone would not provide MongoDB mappings, identifier generation or a broader
entity-identity model. Review those meanings and backend capabilities before adopting a new
canonical name. A change would replace the existing field in `v1alpha1` in lockstep, without
dual fields, wire aliases or a replacement contract family. Affected contracts include
SchemaStorage, authored storage state, both compilers, effective-key validation, projections,
migration snapshots and persistence packs. SQL emitters would still render PRIMARY KEY from
the reviewed canonical meaning. No such wire change is implemented here.

### Explain inferred decisions without changing meaning: proposal only

Currently these two sources emit the same `primary_key: ["id"]`: an explicit identity call
and selection by the documented id default. Canonical equality is desirable, but a user
inspecting a compiled document cannot distinguish the explanation from the field alone.

A proposed extension to existing authoring provenance could record a typed decision like:

```json
{
  "path": "#/schemas/collaboration.User/facets/storage/primary_key",
  "rule": "identity.id",
  "fields": ["id"]
}
```

It should carry the existing source origin when available, remain explanatory rather than
semantic input, and preserve equal canonical digests for explicit/inferred equivalent meaning.
Review the existing authored-state/source-map contracts and update subprocess encoding and
decoding together. Engine inspection could surface the reason; packs should consume the
resolved canonical identity without relying on its authoring history. This provenance
extension is not implemented or silently stored in semantic metadata.

### Canonical self-match validation gap: proposal only

Before: arbitrary IR using `kind: "same-as"` on a cross-schema relation may pass the current
Engine validator even though its declared contract is self-referencing. Engine join planning
can omit workspace predicates and migration snapshotting can target the source table.
The prototype's `.same` validation now rejects that misuse before emission.

Proposed Engine behavior: reject missing/non-self through relations with a specific storage
constraint diagnostic, and validate target/match fields before planning. Authors must express
cross-schema mappings with existing `references`, not rely on automatic reinterpretation.
This needs no new IR shape: update the current SchemaStorageConstraint semantic checks,
regression tests, diagnostics and compiler-facing reporting. Both compilers and packs would
then receive a consistent Engine rejection instead of differently interpreted invalid meaning.
The broader canonical validation fix is separate from this prototype; it is recorded here
rather than claimed as implemented.

### Whole-schema inputs: fix compiler lowering, retain IR

Canonical operations already support `input.schema` and a whole-input reference with no
field name. The Python encoder previously accepted the schema input itself but rejected
references to it when lowering an HTTP body. The focused fix emits the existing reference
shape, covered by a compiler regression test and the collaboration example.

### Input-field assignments: distinguish frontend gaps from IR gaps

Before: the Python authored-state input reference identifies a positional SDK port. It
cannot directly identify a field inside its one schema input through the proposed typed API.

Desired authoring: `operation.input.field(Request.title)` carries both the input port and
source field. Canonical input references already have a `field` name. Top-level schema
field references are an **author/compiler lowering change**.
The proof now carries an optional top-level field in `OperationPortRefState` and encodes it
as the existing canonical input reference `field` for HTTP mappings and top-level mutation assignments. The existing subprocess
codec transports the additive authored-state member; no Runtime IR extension is introduced.
Out-of-range ports and field paths on inappropriate port shapes are rejected. Deeper direct-assignment paths remain unsupported by the current reference contract.

For deeper nesting, a proposed source such as `request.address.city` needs a separate
investigation. Direct mutation input assignments have no general path, while transaction
values already have `path`. First assess existing expression/transaction lowering. If a
new canonical path is justified, review an in-place `v1alpha1` change with explicit null,
missing-field, and type rules. A change would affect persistence assignment contracts,
Engine validation/planning, both compilers, projections, and consuming persistence packs.
Do not flatten schema fields into new operation ports or change meanings silently.

### Dependency DAGs: an edge table is not an acyclicity guarantee

The existing acyclic constraint handles the task parent relation. A dependency edge schema
with two references establishes uniqueness and workspace consistency, not a whole dependency
DAG. It also does not by itself forbid a self-edge.

A future proposal must demonstrate a named constraint over an edge relation, specify nodes,
source/target fields, workspace scope, and write/concurrency behavior, then assess Engine
validation, both compilers, and backend capability enforcement. Never equate a successful
IR validation or a parent-tree constraint with that guarantee. This proof adds no such IR.

### Property identity and diagnostics

Consider whether explicit nominal property types would improve identity-sensitive authoring
enough to justify more syntax. Start by improving diagnostics to name actual and expected
properties, schemas, fields, and source locations. Do not pretend UUID-shaped strings are
nominal types or make host-language class identity canonical.

## After review: production implementation

1. Integrate the reviewed domain imports, facade and typed contracts into the author package. Update
   repository examples and callers together; avoid a parallel legacy authoring surface.
2. Split authored-state contracts and builders into foundation, properties, schemas,
   composition, behavior, interfaces, reads, transactions and orchestration packages.
   Preserve canonical meanings and explicit identities.
3. Update compiler imports and subprocess dataclass serialization together when moving
   Python classes: the current snapshot protocol includes their module-qualified names.
   Do not add a new contract family or compatibility migration layer.
4. Add the remaining property families, presence/query typing, projections, and transaction
   branches/savepoints using reviewable examples and capability-specific tests.
5. Package typing metadata and check installed-wheel consumers. Retain zero runtime
   dependencies for the author SDK.

## Verification and acceptance

Run the [proof command](../../../source/plugins/authoring/python/compiler/tests/consumers/README.md#run-checks).
It checks both type checkers, marked invalid programs, runtime construction errors,
real subprocess compilation, Engine validation, source origins, reordered declarations,
and semantic digest parity across equivalent preview/current-Python/TypeScript declarations,
including typed contexts, store defaults, nested read shapes, and transaction guards.
The parity fixtures cover properties, fields, storage, defaults, nullability, a renamed
projection, inheritance, partial abstract storage, absent ports, HTTP facets, and explicit
effect participation/defaults; they are not a claim of complete cross-language parity.

The move-task example is a graph of contracts and a serializable requirement. It neither
executes authorization nor proves database isolation, handler correctness, constraint backend
coverage, or concurrency behavior. The custom participant operation is an explicit
implementation boundary. Review these limits alongside the syntax before approving the
production redesign or any semantic proposal.

## Relationship-based storage references

The review prototype also accepts a concise form that reuses a declared field relation:

```python
Storage("task_dependencies").references(
    "TaskWorkspace",
    through=cls.task_id,
    match=(cls.workspace_id, Task.workspace_id),
)
```

The relation remains `relation(cls.task_id, Task.id)`. Its target supplies the leading
reference pair; storage supplies the additional pair. Multiple pairs use an explicit tuple
of pairs. The original `fields`/`target` form remains appropriate for constraints without
navigation. Both forms lower to identical existing `StorageConstraintState` and canonical
`references` values; no IR extension or application relationship matching was introduced.

Each capture collects pending references independently, resolves them against fresh lowered
relations (including inherited relations), and preserves constraint ordering. No hook is
replayed, builder mutated, relation inferred, or previous capture result reused. Missing
relations, wrong target owners, duplicate source/target fields and constraint names, unreachable
targets, and mixed source owners fail capture. Standard checkers reject non-field arguments
and mixing the two signatures; ownership and property compatibility remain runtime/Engine
checks. These are storage requirements, although the current Engine also consumes them when
planning related reads. They are not executable authorization or workspace access policies.

| Public API                                   | Owning system / canonical contract                     | Defaults and checks                                                                                | Regression evidence                                                                                                                                    |
| -------------------------------------------- | ------------------------------------------------------ | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `Storage.references(through=..., match=...)` | Author storage facet → existing composite `references` | No inferred relation; explicit nonempty matching pairs; deferred ownership/reachability validation | Equivalent explicit declaration digest, inherited relation, repeated/failed captures, invalid signatures, existing Engine join/FK and subprocess tests |

Moving additional match predicates into canonical field relations remains a separate semantic
proposal requiring review. It would need independent read semantics without storage, explicit
storage enforcement selection, compiler/subprocess updates, Engine validation/planning changes,
and pack impact analysis. This convenience does not implement that proposal.

The complete collaboration example was captured again through the real compiler subprocess
and Engine validator. Its semantic digest remains
`sha256:fe651c73b5f8e8e61a5f605b73b7bc31b93e8483edc1eb5100d736eecda059ff`,
matching the preceding explicit-tuple example. At that checkpoint the proof passed 87 runtime/parity tests;
both mypy and Pyright accepted the positive declarations and rejected all 63 marked-invalid lines.

## Official SDK capability inventory and expansion status

The checked-in [entrypoint inventory](../../../source/plugins/authoring/python/compiler/tests/consumers/capabilities.json)
records the source and owning domain of 1,650 Python/TypeScript exports and declared public
members, including exported support contracts. These are source surfaces, not 1,650 distinct
features. The discovery test fails on added, removed or moved entrypoints until the inventory
is reviewed. Each entry records implementation status, prototype spelling and regression
references. An inherited raw SDK method is never evidence of redesigned API support.

This inventory deliberately records missing work. The complete official-SDK expansion is
**not accepted as complete** while capabilities remain missing. An exported adapter or a
passing global check alone is not proof of semantic coverage. Remaining implementation work
is not an Engine blocker.

| Domain                       | Implemented in this expansion                                                                                                            | Remaining prototype work                                                                                                                                     |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Projections                  | Explicit purposes, class selections/renames, builder pick/omit/rename, policies and usage; detached builder registrations                | Builder-handle transaction values; broader per-field usage typing, including nullable array combinations                                                     |
| Composition                  | Typed consumption/provision, authored project stores, group namespaces, context-free policy rules; complete coordinated/reporting parity | Feature-owned registration variant evidence; complete application execution/navigation/interaction configuration and metadata                                |
| Properties/types             | Boolean, scalar literals, Python enum declarations, formatted strings, basic numeric constraints and metadata                            | Temporal constraints, full numeric formats, composites, unions, records, tuples and generic type-expression contracts                                        |
| Schemas/fields               | Nested/forward schema fields, policy handles, required/create-only/context/transition/sensitive modifiers and basic metadata             | Generated values, field sources, reverse relations, full query capabilities, geometry/dynamic/unknown, schema invariants/query-derived schemas/storage views |
| Storage                      | Typed indexes/predicates, namespace/kind, partition bounds/series/layouts, no-overlap, existing identities/references/self matches       | Complete hooks, constraint descriptions, advanced index configuration and independent backend planning evidence for each variant                             |
| Expressions/policies         | Literal values, typed arithmetic/comparisons/logic, required/provided contexts and rules                                                 | Temporal/spatial expressions; numeric/composite registered computation handles and transaction evaluation                                                    |
| Operations/failures          | Field-port declarations, roles/scopes/checks/execution settings, typed mutations and failure profiles                                    | Failure payloads/default profiles at feature scope, complete query parameter/envelope bindings and output arrays                                             |
| Reads/mutations/transactions | Existing typed read shapes; mutation assignments/returning/failure mappings; branch/savepoint lexical scopes and read-only transactions  | Full read parameters/predicates/computations/pagination/reverse/count; transaction evaluate; full independent control-flow parity                            |
| Interfaces                   | Representations, cookies/form/multipart/query-object inputs, typed response headers, WebSocket/RPC/schedules                             | Exhaustive mapping/representation variant parity and documentation; facet metadata                                                                           |
| Events/workflows             | Typed event payloads/listeners and emission values with operation ownership                                                              | Complete workflows, waits, compensation, cancellation, forks/joins and race handling                                                                         |
| Interaction/themes           | Inventory only                                                                                                                           | Typed surfaces, views/parts/presentations/navigation and theme modes/tokens/aliases                                                                          |

The inventory status is conservative: a broad official entrypoint remains missing when only
part of its behavior has been covered. Existing canonical input-assignment field-path limits
and unsupported dependency-graph guarantees remain separately recorded semantic proposals;
they must not be used to classify ordinary unfinished adapters as blocked.

### Projection contracts

Purpose is now required for both class and builder declarations:

```python
from dryv.author.schema import Projection
from dryv.author.schema.purpose import CREATE

@domain.projection("CustomerRequest", source=Customer, purpose=CREATE)
class CustomerRequest(Schema):
    name = Field.project(Customer.name)

CustomerRequestHandle = domain.projection(
    "CustomerRequestHandle",
    Projection(Customer).purpose(CREATE).pick(Customer.name),
)
```

A builder result is a `ProjectionSchema` handle accepted by operation schema ports and
mutation returning declarations. It has no synthesized class members. Transactions accept
builder handles as input/output schemas, forward whole symbolic values to operations, and
return whole values with `result(projection, value)`. Schema identity and lexical scope are
checked at capture; equal-looking projections are not interchangeable. Field-by-field binding
for a dynamic projection is not advertised, because its usage overrides and renamed members
cannot be inferred from arbitrary selections by standard Python typing.
Class projection modifiers lower as local canonical usage overrides; they do not modify
source descriptors. Non-usage modifications, such as changing a projected field to system,
remain rejected. Omit-based selections can grow when source fields are added.

### Coordinated project evidence

The Python [coordinated author](../../../source/plugins/authoring/python/compiler/tests/consumers/coordinated/author.py)
and standalone reporting app compile through the real subprocess and Engine validator.
Tests execute the original TypeScript source bytes unchanged inside a temporary consumer
project linked to the maintained author package. Both complete canonical documents/digests
match their counterparts. Tests do not rewrite the official example or add schemas to make
field ports resemble schema ports.

Project stores participate in snapshot-local app scopes without mutating the composed apps.
Shared authored references retain identity. Group namespaces survive default-store lowering.
Relationships declare reference enforcement and an explicit `Resolver(application, operation)`;
transport, policy rules, storage access, implementation provision and consumption remain
separate contracts.

### Other implemented contracts and limits

`Input`/`Output` classes describe named value ports without registering canonical schemas.
Absent ports remain absent. Direction errors are checked at construction; further static
restrictions for the author-only field-port markers remain necessary. Schema-class ports keep
the existing directional generic types.

Typed mutation assignments reject incompatible Python value types and validate field and
operation ownership. Assignment values lower to existing canonical assignments; no nested
path extension or input flattening is introduced. Storage partition declarations retain
explicit field ownership; Engine validates layout and backend applicability.

HTTP headers reference field handles and reject fields from unrelated output schemas.
Representations and non-HTTP facets remain transport configuration. Event emission values
preserve payload types and reject another operation's input/output values. Listeners remain
contracts, not running subscribers. Transaction child scopes can use ancestor values, while
branch/savepoint values cannot escape their lexical scope. Read-only mode is explicit and
does not infer stronger isolation or access permissions.

### Canonical output limit discovered during expansion

The existing Engine `OperationPortRef` forbids a field selector on outputs, and both
canonical operations and the compiler support one output. Official authored output lists
with more than one member are rejected by the existing compiler. The prototype preserves
this diagnostic rather than inventing an output schema. `Operation(output=SomeProperty)`
returns a directional `ValueOutput[T]`; a schema class remains a schema output. Named
`Output` declarations are explicitly rejected because inferring a structured output from
them would introduce meaning the author did not declare. Their future treatment needs
review; existing canonical schema outputs already express structured results.

Named input fields preserve declaration order and field-to-index bindings. This matches the
official ordered port contract; reordering schema registrations remains independent of field
port ordering. No output-field reference extension is included.

## Completion review: typed capabilities and remaining acceptance work

This expansion is **not full official-SDK acceptance**. Missing/partial inventory rows remain
unfinished implementation or evidence, rather than Engine blockers. No production SDK replacement,
commit, push or Runtime IR extension is included.

The entrypoint inventory now uses the installed TypeScript AST/type-checker API through the
repository's existing `typescript-parser` dependency, rather than a formatting-sensitive regular
expression scanner. Python discovery includes nested namespace factories and dynamic string-format
helpers. Both catch previously skipped public entrypoints. The
[semantic catalog](../../../source/plugins/authoring/python/compiler/tests/consumers/semantic_capabilities.json)
groups 1,650 surfaces into 498 declaration/capability families. These are review families, not a
completion percentage. Every member variant remains independently visible. Coverage tests reject
unmapped surfaces, missing evidence files/test functions, and implemented families with uncovered
variants. Catalog metadata still needs finer capability-specific review before full acceptance.

### Working review examples

| Example                                                                                                              | Added meaning                                                                                                                                         | Evidence                                                                                  |
| -------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| [Advanced values](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/advanced.py) | Named composites, records, typed pairs, temporal formats/constraints, explicit canonical generic parameters and applications, nested type expressions | Independent official Python property/generic digests and subprocess validation            |
| [Reporting](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/reporting.py)      | Typed parameters, predicates, ordering, offset/keyset pagination, computed fields, reverse selections and counts                                      | Basic read digest matches both SDKs; complete example passes subprocess/Engine validation |
| [Approval](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/approval.py)        | Typed workflow ports, calls, waits/correlation/timeouts, compensation, nested workflows, parallel fork/join, cancellation and execution storage       | Basic workflow digest matches both SDKs; full example passes subprocess/Engine validation |
| [Interaction](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/interaction.py)  | Surface, list/detail/edit parts, presentations, destinations/transitions and typed light/dark theme tokens/aliases                                    | Theme digest matches both SDKs; full example passes subprocess/Engine validation          |

Each has a root `<name>_author.py` entrypoint so actual subprocess discovery imports the same source
an author reviews. Existing collaboration/coordinated examples remain separate. Callbacks construct
contracts; custom operation handlers, authorization, event delivery and UI rendering are not supplied.

### Type and ownership boundaries

`Property.composite(Address)` consumes a named `Composite` declaration with typed `Field` members.
It registers a reusable value, not another schema. Records preserve key/value types; the typed
`Property.tuple` preserves exact singleton and pair types. Larger tuples and `Type.tuple`
retain canonical element meaning without claiming inferred positional Python types. Union
convenience currently supports two explicitly named members; broader union arities remain unfinished.

Canonical generic `type.Parameter` declarations are not Python `TypeVar` objects. Applications
validate arity and reject free parameters, and lower existing type-expression arguments. Dynamic
applications and object expressions expose canonical-value contracts; they do not manufacture
Python attributes. `Type` and `Token` factories reject direct construction from serialized state.
Temporal values remain canonical strings; temporal constraints do not promise Python datetime
parsing. Additional numeric formats delegate to the existing official definitions.

Field nullability applies to the entire field value. Author nullable arrays as
`Field(Text).array().nullable()` (`Field[list[str] | None]`). A prior typing assertion incorrectly
advertised nullable elements for `nullable().array()`; that order now raises an authoring diagnostic.
Static enforcement differs between checkers; the negative fixture also checks the expected result
assignment. Projection of an already-nullable source into an array needs further API work. Nested
field-array usage is rejected; nested `Type` expressions represent nested collection semantics.
This limitation is not a canonical IR blocker.

Query callbacks receive typed `Row` and `Arguments`; parameter symbols are owned by their
`Parameters` class and callback scope. Escaped symbols, foreign parameters, duplicate pagination
strategies and invalid cursor bindings fail. Operators remain bounded by the existing read contract;
field-query capability vocabulary does not imply all operators exist in stored read predicates.
Related collections need explicit stable ordering including identity fields, as required by Engine.
Computed queries use explicit typed contexts named `record` or `schema`, matching current Engine
rules. Query computations do not bypass sensitive-field or read-policy restrictions.

Workflow sources resolve against a fresh snapshot-local step map. Step reuse, foreign input/output
ports, missing bindings, foreign values and transition owners fail before canonical validation.
Engine remains responsible for graph reachability, compatible flow types and supported control-flow
semantics. First-success join/output aggregation still needs complete adapters/evidence. Nested
workflow-step compensation now has a complete typed adapter, independent TypeScript parity
and subprocess/Engine regressions. Nested schema field paths have independent official Python parity; deep composite-value paths remain unfinished. Policies and race/failure settings remain explicit.

Theme roles require color tokens. Aliases use authored token handles, validate collection ownership,
and reject cycles. All existing token kinds are expressible; enum namespaces, complete metadata,
exhaustive theme/interaction parity remain unfinished. Author-side alias traversal now has an
iterative 1,100-alias regression; this does not establish Engine/backend depth guarantees. View contexts use
typed slots; present/collect/invoke remain separate declaration kinds and part reuse is rejected.
The unsupported multi-field `Output` marker was removed from public imports; canonical operations
retain their existing single output, with schema outputs for structured results and property outputs
for scalars. Transaction calls now carry scalar outputs as scoped `Value` objects; transaction
`evaluate` consumes a distinct typed `Computation` handle.

### Remaining acceptance work

Complete the missing/partial variants in the catalog, including field sources/generation/query
families, schema invariants/derived schemas/views, storage-hook backend-specific evidence,
expression temporal/spatial contracts, query-operation mappings, failure payload/default profiles,
feature-owned registration variant evidence, projection-handle transaction plumbing, exhaustive
transport mappings, workflow variants/metadata/deep paths, and interaction/theme ownership and
independent parity for every variant. Basic examples and global passing checks do not close these
items. Existing nested mutation-assignment limitations and unsupported dependency DAG guarantees
remain separately documented semantic proposals.

Feature registration now shares a private typed declaration scope with group registration. Features
can own properties/generics, schema/projection declarations, expressions/computations, policies,
failures, events, reads/transactions, operations, views and workflows. Group-only facets, parents,
surfaces and themes remain group-owned; a Feature is not a Group subtype. Existing compiler feature
ownership is preserved, and mixed declarations match independent official Python IR. Feature failure
default profiles and explicit failure payloads are available; exhaustive variant evidence remains open.

Storage hooks now use typed change values rather than field-name dictionaries:

```python
Storage("records").hook(
    "NotifyCreated",
    Notify,
    bind(Notify.input.field(NotifyInput.id), Change.current(cls.id)),
    event="insert",
    timing="after-commit",
    coverage="managed-writes",
)
```

`Change.previous(field)` and `Change.id()` cover the other existing sources. The shared `bind`
action returns a distinct `HookBinding`; field, context and change bindings cannot be exchanged.
Bindings check operation ownership, duplicates, schema field ownership and row availability. Engine
validates required inputs, value shapes and synchronous operation requirements. Hooks do not imply
transaction participation, access, effects or an executable handler. Backend enforcement support is
separate from this canonical declaration evidence.

Run `python capability_inventory.py --require-complete` from the proof environment to check full
coverage acceptance. It currently exits unsuccessfully while missing/partial families remain. This
is separate from the passing regression suite and prevents a green package check being presented as
full feature acceptance.

### Additional hidden-semantics regressions

Composite properties accept only their canonical field capabilities (value references, geometry,
presence/nullability/array usage and field metadata). Schema facets, relationships, defaults,
mutation modes, field policies/query capabilities and projected fields cannot be silently discarded
by `Property.composite(...)`. Regression tests first reproduced the discarded-default/facet cases;
the adapter now diagnoses them.

Explicit null defaults previously lost their presence flag during snapshot capture. Investigation
confirmed that existing `v1alpha1` already distinguishes omission from explicit null: Engine wraps
an authored null in `CanonicalValue` while an omitted default remains absent. Authored field
contracts now retain an internal `default_present` flag, and canonical lowering emits null only
when explicitly authored. The internal flag never enters Runtime IR.

The previous rejection was removed after a failing regression reproduced the loss. Omitted, null
and literal defaults now pass actual subprocess capture and Engine validation and match an
independent TypeScript declaration's semantic digest. No sentinel, IR extension or new default
semantics was needed. These checks prevent this resolved author/compiler defect from being
misclassified as an Engine contract blocker.

### Production declaration completion checkpoint

`Schema.invariants()` declares local named value requirements. Its boolean expression handles
lower to canonical schema invariants; storage predicates remain storage constraints. Inherited
requirements travel through `extends`, without replaying hooks on a descendant. Failed hooks leave
registered declarations untouched. Engine diagnostics still check the canonical value context.

`@group.schema("Rows", query=NamedRead)` declares an existing canonical query-derived schema.
Its class must have no authored fields, inheritance or projection. Dynamic query selections do
not manufacture Python attributes. Query-derived classes are accepted by schema-consuming APIs;
they remain separate from projection schemas and read `Shape` declarations.

`Operation.query` accepts typed parameter bindings made with `bind(Parameter, InputField)` or
`bind(Parameter, Policy.field(ContextSlot))`. It checks required/optional parameters, duplicates,
parameter ownership and operation direction. A missing-result failure is explicit. Binding a read
does not infer store access, effects, policy requirements or implementation provision.

`Operation(output=Item, array=True)` has an `ArrayOutput[Item]` handle. Scalar property arrays
use the same handle with their scalar element type. HTTP, event emission values, workflow outputs
and transaction calls preserve the list type. Item fields cannot be selected as though the array
were one object. No placeholder schema is created to represent the array.

Money declarations distinguish explicit decimal precision/scale from integer minor units. Enum
`Member` metadata references actual members of the declared Python enum. `FilterSet.ALL` requests
compiler expansion of only the capabilities supported by the field target and usage. The former
`PREFIX` token incorrectly emitted `prefix`; field capability lowering now emits canonical
`starts-with`. Read comparison `prefix` remains a separate existing canonical operator.

HTTP, WebSocket, RPC and scheduling expose their canonical description fields. HTTP failures
accept explicit representations. Facet attachment checks ownership before claiming any of the
provided configuration, and attached facets reject later mutation. None of these methods changes
operation contracts, registers an operation or grants access.

### Composite invariant distinction

Composite invariants canonically contain boolean expression references. They do not have the
names, messages and descriptions of schema invariants. Use
`Property.composite(Address, invariants=(ValidAddress,))` for the composite contract. A composite
class cannot override the named `Schema.invariants()` hook; the Author diagnoses this rather than
discarding the named requirement's additional meaning. Independent TypeScript compilation checks
that the expression-reference form lowers to the existing composite invariant contract.

### Generated-column restriction verified during production completion

The existing Engine accepts generated columns only for `area`, `centroid` or `envelope` of a base
geometry field. General arithmetic generation is rejected with `ir.schema.generated_expression`:
“generated columns require a spatial function of a base geometry field”. The generated-arithmetic
regression reproduces that restriction; it is not relabeled as implemented arithmetic persistence.

Use typed `expression.area(Boundary.outline)`, `centroid(...)` and `envelope(...)` calculations,
registered through `group.computation(name, expression)`. Spatial sources retain their schema
ownership in author-only metadata. Generated fields and invariant consumers reject a foreign
source even when field names match; canonical lowering still uses the existing spatial expression.
No storage, mutation mode, field or schema is inferred. Area requires an explicit double result;
spatial geometry results still obey the existing Engine SRID, shape and nullability rules.

A separately reviewable improvement would broaden Engine validation and downstream planning to
safe arithmetic generated expressions. Existing expression nodes can describe arithmetic, but
backend planning, null propagation and result-type guarantees must be specified and tested before
that semantic restriction is changed. No such Engine or IR semantic extension is included here.

### Whole-value projection transactions

`Transaction.call(name, operation, value)` accepts one complete `ObjectValue` as an alternative
to individual field bindings. `result(schema, value)` returns it without reconstructing an
object or manufacturing a schema. A complete value cannot be mixed with field bindings. Both
class schemas and builder projections retain the exact registered schema reference; app defaults
resolve the transaction store as before and add no effects, access, or participation. Explicit
operation participation remains necessary.

The [production example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/projectionflow.py)
compiles through the project interpreter, validates with the Engine, and has an independently
authored TypeScript equivalent in `fixtures/projectionflow.ts`. Regression coverage in
`tests/behavior/test_projection_transactions.py` checks canonical digest equality, repeated capture,
foreign scopes, same-shaped foreign schema identities, mixed bindings and recovery after a
failed capture. Consumer checks reject incompatible class-schema values in both mypy and
Pyright; dynamic projection identities remain a capture-time check. This uses the existing
canonical transaction value contract and needs no IR change.

### Explicit nested workflow compensation and symbolic handle construction

`Nested(child).compensate(Call(Undo).input(Undo.input, nested.output(ResultPort.result)))`
attaches an operation compensation to a nested workflow step. It lowers exclusively to the
existing step compensation contract, just as `Call.compensate` does. An explicit compensation
is a dedicated, unattached call, with every input bound; it cannot be shared with another step,
attached as a normal step, or acquire its own nested compensation. This does not infer a failure,
cancellation or race policy, execute undo code, or promise delivery/durability. Those contracts
and implementation responsibilities remain separate. The shared capture checks apply equally
to normal and nested invoking steps, including ownership after failed captures.

The focused `capability_examples/nestedcompensation.py` consumer has independent TypeScript
canonical digest equality and real project-interpreter capture followed by Engine validation.
`tests/behavior/test_workflow_compensation.py` includes foreign workflow sources, missing compensation
inputs, reuse and failed-capture recovery. The public `Value`, `ObjectValue`, `FieldBinding`,
`ContextBinding`, `Result` and `FlowValue` contracts no longer accept raw references or lowering
callbacks through constructors. Consumers obtain them from typed transactions, `bind`, `result`
and workflow ports; marked-invalid consumers and reproduced runtime constructor regressions
verify this boundary. Internal factory methods are implementation details, not an authoring
escape hatch. No canonical or wire contract changes are involved.

### Read-local expression ownership

Computed read members retain their authored context declaration and spatial field-source metadata.
Read rules use the same ownership check: a `record` or `schema` context must describe the read
source or an ancestor, and spatial field references must belong to that ancestry. Equal field
names on an unrelated schema do not establish ownership. This prevents silently rebinding a typed
authoring expression to a different source while preserving canonical query-local context paths.
No extra context, schema, or expression is synthesized. Engine validation still governs result
compatibility and sensitive/read-policy-protected fields.

The focused `readownership.py` example covers an abstract base, a stored descendant, a computed
selection and an explicit read rule; independent TypeScript digest parity and actual subprocess
validation are in `tests/behavior/test_read_context_ownership.py`. Regressions reproduce foreign ordinary
and spatial contexts before the fix. This does not establish schema-valued computations or deep
composite-field paths; those remain separate completion work.

### Named structured values retain their declared shape

Registered composite properties retain their authored class shape as private author-only metadata.
Field modifiers, projections and inherited descriptor binding preserve that metadata. It is neither
serialized nor reconstructed through a process-wide registry; canonical references and source
origins remain the authority for compiled meaning. Dynamic records, unions, generic applications
and dictionaries do not acquire invented Python attributes.

Structured field selections produce `ObjectValue[Shape]` / `ObjectExpr[Shape]`, subtypes of the
corresponding general `Value[Shape]` / `Expr[Shape]` contracts. Only structured handles expose
`field`. This design is checked by both mypy and Pyright: a generic bounded-self method alone
was insufficient to reject nullable and array dereferencing consistently. Scalar, nullable and
array results therefore retain the general handle without a field-access method. Omission is
separate from nullability, so optional-object traversal has a capture-time present-object check.

Operation-call/computation results, transaction policy-context access, workflow inputs/outputs and event payloads
preserve the same named shape. Property-composite event correlation validates authored member
ownership without treating a composite as a registered schema. Paths are built from field handles,
not repeated string segments. The [structured example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/structured.py)
has independent TypeScript canonical digest equality and actual project-interpreter compilation
followed by Engine validation. Its Engine negative cases reproduce the existing binding restriction
`binding paths cannot dereference optional or nullable values` under `ir.query.invalid` and
`ir.workflow.source_path_invalid`. No hidden schema, flattened input, or IR extension is involved.

Optional/null-safe expression navigation remains a separate Author design gap: the present-object
restriction demonstrated for value bindings must not be advertised as proof that Engine rejects
all optional expression contexts. Typed array indexing and dynamic structured shapes remain
separate completion work.

### Context references remain owned dependencies even without IR context declarations

Portable expression context nodes carry names and paths; their author-only context classes do
not become canonical schemas. The Author therefore keeps a group-owned dependency record for
each expression/computation: its declared context, original field sources and declared output
property. Capture resolves these references against the full composed graph on every snapshot.
This validates otherwise-unused declarations too, without synthesizing IR members or retaining
application-specific results. Forward schema registration and failed-capture recovery are covered.

Expression values retain their context declaration provenance through arithmetic, comparisons,
logical operators and nested field selection. A callback cannot substitute another context with
matching member names. Context-free registration rejects contextual values unless the explicit
context/build contract is used. `Expr` constructors are closed so public construction cannot drop
that provenance. Regressions in `tests/behavior/test_expression_ownership.py` reproduce uncomposed and
unregistered context schemas, unreachable computation outputs, mixed-context callbacks, logical
and arithmetic composition, and standalone spatial source dependencies.

These changes do not extend operation-port references. Nested direct mutation input assignments
remain a separate limitation; transaction/workflow/expression paths use their existing contracts
and do not flatten or manufacture operation inputs.

### Transaction construction handle

`Construction` is the typed whole-object binding returned by `Transaction.object`; it is also
available through `dryv.Construction` and the transaction domain. It is a subtype of `Value`
but deliberately exposes no member-navigation method. It preserves exact authored class identity
for whole-operation inputs and results. Field bindings may use the general covariant `Value`
contract, allowing a non-null literal to bind to a nullable field without changing either type.
Canonical identity and value constraints remain Author/Engine checks.

`Transaction.literal` and `Transaction.object` lower exclusively to existing literal/object
transaction values. Literal canonical-JSON compatibility and finite numbers are runtime checks;
no schema is created, no record executes and no default effect, access or participation is inferred.

The [construction example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/construction.py)
and its independent native Python declarations have equal complete semantic digests. The
TypeScript comparison deliberately excludes the record literal: its current transaction `binding`
helper treats a plain JSON dictionary as a schema-object binding. The preserved
`construction-record-limitation.ts` fixture reproduces `value binding path does not traverse a
named object` during Engine ingestion. This is a TypeScript author lowering defect, not a new
Python/Engine restriction. A separate TypeScript improvement should distinguish literal record
values from schema-object bindings using the existing `literal` and `object` contracts; no IR
extension is needed.

The [control-flow example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/controlflow.py)
adds subprocess/Engine validation and independent TypeScript digest equality for contextual
guards, scalar evaluation, both branch arms and explicit savepoint recovery. Its callbacks only
collect declarations. Failed child configuration expires child values; ancestor values remain
usable and a subsequent snapshot starts fresh. This evidence supplements the earlier adapter
scope tests without claiming all transaction or workflow variants are complete.

### Schema-valued computations and computed selections

The [object computation example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/objectcomputation.py)
uses the same `Group.computation` entrypoint for properties, schema classes and builder projection
handles. Property outputs retain `Computation[Context, Value]`; schema outputs return
`ObjectComputation[Context, Schema]`. These are typed authoring handles over the existing
expression and value-reference contracts, never new IR declarations or synthetic properties.
Class outputs require the declared class identity; builder projections keep their exact handle
identity and expose no inferred fields. `slot(ProjectionHandle)` binds the complete opaque value.

`Transaction.evaluate` preserves scalar, named composite, schema and projection result types.
Context binding checks include declaration kind, slot ownership, symbolic scope and schema or
projection identity. Explicit schema inheritance remains accepted for context inputs. These checks
are needed at capture because unrelated builder projections share the Python type `Schema`;
standard Python typing cannot distinguish their authored identities. Missing output registrations
remain deferred until capture, and failed captures do not cache app-specific results.

`computed(...)` returns `Computed[Value]` or `ObjectComputed[Schema]` declarations for explicit
read shapes. They lower to the existing computed selection's expression/type references. The
complete example matches independently authored TypeScript semantic digests and validates through
the actual project-interpreter subprocess. Both import choices expose identical underlying handles.

Stored reads retain the Engine restriction `ir.query.invalid: stored query expressions require
local record fields`. A schema-valued local field is supported; returning the entire root record
is rejected. The regression `test_whole_record_stored_read_computations_preserve_the_engine_restriction`
reproduces this distinction. Any future whole-record support must explicitly account for sensitive
fields and read policies; removing the protection is a separate Engine semantic proposal. No
such change is included here.

### Semantic inventory refinement

The frozen baseline preserves every original Python/TypeScript entrypoint obligation. Its initial
bucket labels are historical discovery metadata, not semantic authority. Explicit reviewed
capabilities may regroup aliases or split behavior variants while retaining all obligations.
Transaction evaluation and computed read selections now have distinct reviewed rows with their
defaults, output typing, runtime/Engine restrictions, examples and independent evidence.

The acceptance command audits the entire mapping before considering completion: missing original
or newly discovered entrypoints, duplicate/unmapped variants, inconsistent implemented statuses,
missing examples and nonexistent evidence functions fail the gate. It still rejects missing or
partial supported capabilities. `tests/inventory/test_inventory_audit.py` verifies these invariants. Evidence
presence cannot establish semantic sufficiency by itself; that remains a review obligation.

### Workflow result aggregation and canonical execution ordering

The [join example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/joins.py)
shows `Join(mode="all", outputs=Pair)` with two explicit result ports, and
`Join(mode="first-success", outputs=Winner)` with one result mapping per branch. No array
aggregation or winner policy is inferred. Cancellation, race-loss handling and compensation are
explicit contracts, not executed by Python callbacks. The example has independent TypeScript
semantic digest equality and actual subprocess/Engine validation.

Engine diagnostics enforce missing branch outputs and branch-local sources. Author checks cover
paired-fork ownership, reused steps, duplicate bindings and foreign workflow values. Failed capture
followed by corrected configuration reproduces the original digest. Workflow symbols now reject
Python truth-value conversion, matching expression/transaction symbols; a regression reproduced
implicit truthiness before the fix.

The comparison exposed an existing Python compiler discrepancy: selecting the same execution
workflows in a different order changed the IR digest. `ApplicationExecutionState` now lowers its
references in canonical pointer order, matching TypeScript. Snapshot state remains untouched.
This affects only an unordered selection of enabled workflows, never workflow step/transition order.

### Guaranteed typed array paths

The [array path example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/arraypaths.py)
uses `value.item(1)` for transaction and workflow arrays declared with `min=2`. Scalar elements
retain their value type; named schema/composite elements retain typed field navigation. The helper
lowers the index as an existing path segment. It introduces no new canonical contract, generated
schema, implicit guard or assumption about actual collection contents.

Only present, non-null field arrays with a canonical minimum can supply guaranteed elements.
Negative indexes, booleans, indexes at/above the minimum and arrays without a minimum are rejected.
Optional or nullable collections do not become present through indexing. Mypy/Pyright reject scalar
and nullable navigation; range guarantees remain capture-time checks because Python types do not
encode cardinality. Dynamic record/generic structure and indexing type-expression array properties
remain separately reviewable capabilities, not inferred from these field-array tests.

Independent TypeScript digest equality and real subprocess validation cover transaction evaluation
and workflow scalar field-port bindings. An Engine regression independently changes the index beyond
its minimum and reproduces `ir.query.invalid: array binding index must be guaranteed by canonical
minimum length`. Author-side class metadata remains snapshot-local authoring information and never
adds fields to IR or mutates the source descriptor.

### Stored-read comparison and cardinality coverage

The [query matrix example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/querymatrix.py)
uses every canonical stored-read comparison operator: equal, less-than, less-than-or-equal,
greater-than, greater-than-or-equal and prefix. Nullable numeric columns accept correctly typed
non-null parameter handles. This does not widen an integer column to accept string parameters;
both checkers reject incompatible values. Enum constants use authored Enum values and lower to
existing scalar constants. Non-finite numeric literals are rejected before snapshot serialization.

Read parameters may be optional independently of field nullability. `zero_or_one()` remains an
explicit cardinality claim validated by the Engine against unique constraints and required equality
filters; an optional identity parameter cannot establish it. The full example matches independent
TypeScript digests and validates through the actual Python subprocess. Author tests separately
reject forged raw `Argument`, `QueryValue`, `Predicate` and `Order` constructors.

Current Engine restrictions are retained with exact reproductions. Prefix requires a string
property; a temporal property has Python string values but is not a canonical string property.
Temporal parameters can participate in comparisons, while temporal literal constants fail with
`ir.query.invalid: constant '2026-01-01' is not a value of the column's property`. Extending constant
validation to temporal values requires a separately reviewed Engine proposal covering temporal
formats and constraints. The author does not relabel temporal properties or discard the literal
to conceal this restriction. Field-query filters and stored-read predicates remain distinct;
`CONTAINS` in a field query facet does not add a stored-read contains operator.

### Group-owned applications and complete graph capture

`Group.application("Name")` registers one canonical group-owned application and returns the same
public typed `App` contract used for root applications. No batch mapping or raw SDK application
object escapes the adapter. The [group application example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/groupapps.py)
separates provision, consumption, surfaces and access. It matches independent TypeScript digests
and compiles through the actual project interpreter and Engine.

Snapshot collection walks root applications, explicitly composed groups and their registered
applications iteratively. Each application/group identity is visited once; cycles in declaration
composition cannot cause Python recursion. Referenced groups and declared stores enter the capture
graph without being added to another application's canonical group memberships or access grants.
Only explicitly configured application/project stores participate in each application's defaults.
All defaults resolve once against the complete fresh graph, before lowering; no results survive
between apps, failed captures or repeated snapshots.

A group-owned application cannot also be captured as a root, which would assign two canonical
identities to one declaration. Duplicate group names and conflicting store identities fail explicitly.
Project-level stores/defaults apply to every reachable application, including registered applications;
a subsequent plain-app capture does not retain project state. Regressions cover these boundaries,
recursive composition, fresh failures, provision/consumption and repeated semantic digests.

### Explicit behavior metadata and policy roles

The [behavior metadata example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/behavior_metadata.py)
adds description, tags and explanations to registered policy/failure handles and event declarations.
Metadata operations retain typed handle identity and update only the owning declaration; detached
snapshots retain their previous metadata. Invalid empty descriptions fail without changing a later
snapshot. No authorization, authentication, provision, access or event delivery implementation is
inferred from metadata.

Policy roles use the closed `PolicyRole` enum through the full facade or singular namespace:
`from dryv.author.policy.role import AUTHORIZATION`. `Policy.role(AUTHORIZATION)` maps to the
existing canonical role. Raw strings are rejected by both checkers and runtime choice validation.
Domain imports and `dryv.PolicyRole` expose the same enum. Independent TypeScript digest equality,
real subprocess/Engine validation and no-hidden-access regressions cover these declarations.

### Explicit reusable invariant value requirements

The [invariant shape example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/invariantshape.py)
uses a named, explicitly registered composite property as the `value` context for one reusable
rule. Two schema classes attach that rule independently. This declares the extra composite type
visibly; no schema or property is inferred, and canonical schema inheritance is unchanged.

For this existing invariant `value` context, Author validates the composite's required fields
against the target schema before lowering. Required field names and canonical property/schema
references must match. A target cannot weaken required presence, non-nullability or array bounds;
additional target fields and stronger bounds are permitted. Descriptors and source declarations
remain unmodified. Other context kinds retain their existing ownership checks; this does not
allow structural substitution for transaction, workflow or read-record schema handles.

The rule lowers unchanged to the existing canonical expression/invariant contracts. Engine
validation still checks its meaning against each actual schema. Independent TypeScript digests,
real subprocess/Engine capture, repeated snapshots, five incompatible-field cases, cardinality
cases and failed-capture recovery provide regression evidence. The extra composite property is
explicit authored meaning, not a hidden input schema or a flattened mutation port.

The installed-wheel smoke check also exposed root-selection ambiguity when a module exported both
its root and a registered child application. Both compiler entrypoint paths now use one typed Author
root-selection helper. Registered group applications remain declarations within the graph and are
not additional compilation roots. Export aliases remain deduplicated; multiple independent roots
still fail. The richer wheel scenario executes this case through the packaged bootstrap, compiles
without Engine in the compiler-only environment and validates with Engine when all wheels are installed.

## Public field source and reverse-field authoring

`Field.sources(...)` attaches explicitly named `Source.value`, `Source.resolve` or
`Source.options` declarations to that field's existing canonical `sources` map. Each takes an
operation output port; `.input(...)` takes an `InputField` and either a compatible field handle,
a deferred field handle, or explicit `Source.current()`. These helpers do not register operations,
provide implementations, grant access or infer persistence. Their purposes remain distinct.

Builders are immutable. A source or related-field callback resolves during fresh capture, allowing
forward references without retaining earlier snapshot results. `Field.related(via=..., inverse=...)`
lowers to existing related-field navigation; ordinary `Relation` remains the separate foreign-key
or reference declaration. Array and field-shape inspection do not execute deferred callbacks.
`Field.defer(target, reason=...)` records an existing canonical deferred relationship: a plain typed
field with an explicit unresolved target, not an automatically created foreign key. The author
contract and closed snapshot registry include this already-supported canonical shape.

Static checks enforce input/output port direction and explicit input field-value types. Current-value
compatibility, complete bindings, related navigation validity and source-purpose eligibility retain
their canonical checks; no stronger static guarantee is advertised. Sources and relationships cannot
be added to projection-local fields. Related, relation and deferred declarations are mutually
exclusive on a field. See the public field capability example and author-only regressions; compilation
acceptance remains a separate checklist pass under the revised goal.

Field defaults additionally accept typed registered `Calculation` handles and explicit JSON object
literals for schema/composite-valued fields (including nullable and array usage). Scalar defaults
retain their value-type checks. Object member eligibility remains a canonical check; no invented
Python record instances or inferred literal attributes are advertised.

`query.Selection` and `query.select` expose the existing `default`, `optional`, and `never` field
selection modes. Passing a mode enables only that query declaration; it does not make the field
omittable, nullable, sensitive, authorized or persisted. Author capture and compiler encoding retain
this already-supported canonical member; omission retains the existing unspecified default.

## Schema registration and opaque projection consumers

Schema and both projection registration forms accept explicit description, tags, explanations and
JSON examples. Metadata is validated before claiming an identity, and example literals are detached
from caller-owned containers. No canonical identity is derived from a Python class or variable name.

`schema.helpers.Array` (also `dryv.Array`) is authored projection usage configuration.
`Projection.usage(field, array=Array(min=1, max=3))` and `array=False` lower to the existing usage
mapping; serialized `FieldArrayState` is no longer a public constructor input. This supports
nullable-source array overrides without advertising inferred class attributes for dynamic selections.

Opaque `ProjectionSchema` handles are accepted by fields, type references, records and tuples.
Their symbolic context/transaction/workflow values support whole-value forwarding and explicitly
reject guessed member access. Class-based projections retain their explicitly declared Python members.

Query-derived schemas accept typed result selectors: `schema(..., query=read,
selection=(ResultShape.owner,))`. Read shape members and selected field handles become the existing
`from_query.selection_path`. Shape ownership, selected fields and structured endpoints are checked
during fresh snapshot lowering; no named schemas or field paths are fabricated. Generic result
property eligibility remains a canonical concern where Python member metadata is intentionally opaque.

The maintained compiler catalog fixture now uses public `dryv.author` only; its previous native
declarations are retained separately as `catalog_reference.py`. Intentional structural differences
include explicit composite requirements for the reusable quantity invariant, automatic identity
placement and explicit storage-index defaults. Semantic equivalence of those differences belongs
to the subsequent IR verification task. Neither operations, policies, workflow steps nor views in
this fixture execute application behavior.

### Storage authoring pass: indexes and views

`Storage.index(...)` accepts explicit `operator_class`, `text_search`, and
`nulls_not_distinct` options. They lower to the existing index contract. Null equality
requires a unique index; text search retains the existing GIN/GiST and single-field
restrictions. No backend support or enforcement is implied by authoring these declarations.

Query-backed storage objects use `Storage.View` to avoid confusing them with interaction
views. They attach through the local schema hook:

```python
@classmethod
def facets(cls) -> sh.Facets:
    return sh.Facets(
        views=(Storage.View("Titles", query=Titles, lifecycle="objects", materialized=True),),
    )
```

This authoring attachment lowers to existing canonical `Schema.views`, independently of
`Schema.facets.storage`. Omitting `storage` creates no physical table facet, store choice,
access grant, effects or implementation. Lifecycle defaults to `migrations`; materialization
defaults to absent. Namespace and object names remain explicit. Query references must be
reachable from the composed application. Local hooks are evaluated into fresh snapshot state;
removing a view or recovering after failed capture does not retain earlier declarations.

| Public API                                                                   | Owner / canonical destination                | Defaults and checks                                                                                         | Regression evidence                                                                            |
| ---------------------------------------------------------------------------- | -------------------------------------------- | ----------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `Storage.View`, `SchemaFacets.views`                                         | Author storage attachment / `Schema.views`   | Migration lifecycle, no materialization, explicit registered read; duplicate names and reachability checked | `test_storage_contracts.py`, `capability_examples/storagecontracts.py`, marked typing failures |
| `Storage.index(operator_class=..., text_search=..., nulls_not_distinct=...)` | Author storage facet / existing index fields | No optional index behavior inferred; existing combination validation retained                               | Public index example and invalid-combination regression                                        |

These entries establish authoring evidence. The finite checklist deliberately leaves compilation
not checked until the separate compiler pass. The following storage-variants section records
the completed hook, partitioning and store-placement authoring examples.

### Storage hooks, constraints and partition variants

The public [storage variants example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/storagevariants.py)
now demonstrates insert/update/delete hooks; before/after/after-commit timing; both coverage modes;
current/previous rows and change IDs; identity and unique indexes; predicate indexes and all five
index methods; explicit and relation-based references; self matches and acyclicity; and scoped
no-overlap constraints. Hooks declare contracts only: registration does not supply a handler,
effects, transaction participation or access. Existing author checks reject unavailable change
rows, cross-operation bindings and duplicate inputs.

Constraint descriptions now work for deferred relation-based references as well as immediate
constraints. A reproduced public `.references(through=...).describe(...)` failure was fixed by
retaining its description in the pending author declaration and copying it into fresh lowered
state. This uses the existing constraint description member; no IR change is necessary.

Partition examples cover list/default bounds, nested hash partitions, open-ended ranges, and
range series in days, months and years, including explicit step size. Field handles retain schema
ownership; layouts do not infer key changes or backend support. The store example retains explicit
extensions, execution namespace and namespace descriptions, app selection, inherited group choice
and a schema override. The separate single-store example demonstrates the sole-store default.

Every retained storage factory, storage builder method and storage support contract now maps to a
concrete authoring row. Equivalent syntax shares a row; support-state exports map to public typed
constructors rather than requiring raw DTO construction. This mapping establishes baseline coverage,
not backend planning or Engine enforcement. Those checks remain in the separate verification task.

### Expression authoring pass: temporal values and registered operands

The public typed expression namespace now exposes the retained temporal constructors:
`now()`, `duration(...)`, `in_time_zone(value, zone)`, `date(value)`, `time(value)`,
`date_time(value)`, `instant(value)` and `year_month(value)`. They construct existing expression
nodes. `now()` never reads the author's clock. Duration units are explicit keyword arguments;
existing author validation requires non-negative integers and at least one positive unit.
Temporal values retain the SDK's string value type; standard checkers reject numeric inputs,
while format/conversion eligibility and time-zone semantics remain canonical validation concerns.
No distinct nominal date/time types are claimed.

Arithmetic helpers now accept additional operands supported by the existing variadic contract.
Every operand contributes its field sources and context dependencies, including operands beyond
the first two. `expression.reference(calculation_or_condition)` embeds the registered expression
reference without inlining it. It preserves the value type for calculations and boolean type for
conditions. Contextual condition references retain their context requirements; using them as an
unbound literal declaration is rejected. Uncomposed references fail fresh snapshot capture.

| Public API                                                                                                                             | Owner / canonical destination               | Defaults and checks                                                                  | Regression evidence                                                            |
| -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------ |
| `expression.now`, `expression.duration`                                                                                                | Author / existing now and duration nodes    | Symbolic time; explicit nonzero duration units                                       | `test_expression_contracts.py`, `expressionmatrix.py`                          |
| `expression.in_time_zone`, `expression.date`, `expression.time`, `expression.date_time`, `expression.instant`, `expression.year_month` | Author / existing zone and conversion nodes | Explicit input/zone; context dependencies preserved; canonical format checks         | Public temporal calculations, foreign-context regression, marked typing cases  |
| `expression.reference`                                                                                                                 | Author / existing expression reference      | Registered calculation or condition only; preserve ownership, value type and context | Unreachable reference and unbound-context regressions                          |
| Variadic `expression.add`, `expression.subtract`, `expression.multiply`, `expression.divide`                                           | Author / existing arithmetic node operands  | At least two numeric operands; division yields float                                 | Three-operand example, third-operand context regression, marked value mismatch |

The focused [expression matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/expressionmatrix.py)
also covers comparison and logical families, scalar/null literals, typed contextual computations,
nullable spatial calculations and each policy role. Policy rules, required inputs and provided
contexts remain contracts; they do not implement authorization or grant access. The finite ledger
maps retained expression and policy entrypoints to these public examples. The following section records structured literal and contextual computation-reference support;
entrypoint mapping alone does not establish every behavior variant. Compilation stays unchecked
until the compiler pass.

### Structured literals, computation operands and expression metadata

`expression.value(...)` now accepts canonical array, tuple and object data in addition to
scalars and null. Standard overloads preserve scalar and container value types; object keys
must be strings. Container contents are recursively validated at runtime and copied into
canonical literal data. Dynamic objects expose no inferred schema attributes, and nested
arbitrary Python objects remain invalid. This closes an adapter restriction without changing
the existing literal node or its compiler representation.

`expression.reference(...)` also accepts a scalar contextual computation. Its output type,
source fields and required context remain attached. It can be reused in another computation
with the same context; direct unbound registration still fails. This is an ambient expression
reference, not an invocation or context-binding operation. Transaction evaluation remains the
separate entrypoint for computations with explicit value bindings.

Condition, calculation, scalar computation and object computation handles now share typed
`description`, `tags` and `explain` actions over their owned expression declaration. Metadata
changes never execute behavior, alter registration identity or mutate prior snapshots. Tags
retain their existing replacement semantics rather than accumulating across calls.

| Public API                                                                  | Canonical destination                             | Typing/runtime checks                                                                             | Evidence                                                                                                        |
| --------------------------------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `expression.value(list/tuple/mapping)`                                      | Existing literal expression                       | Preserve container value types; string object keys; recursive finite canonical literal validation | Public array/tuple/object/nested examples, detached-literal and invalid-object regressions, marked typing cases |
| `expression.reference(computation)`                                         | Existing expression reference                     | Output type retained; preserve ambient context and reachability                                   | Contextual copy example; unbound computation rejection                                                          |
| `Expression` / `Calculation` / `Computation` / `ObjectComputation` metadata | Existing expression description/tags/explanations | Owned declaration only; unchanged identity and fresh capture                                      | Condition/calculation metadata example and detached-snapshot regression                                         |

The expression baseline guard now includes exported declaration methods and support contracts,
not only factory namespaces. Raw node/state access maps to snapshot/compilation evidence rather
than a public serialized-state escape hatch. Object-valued computation consumers already use
explicit schema/shape handles and transaction evaluation; this scalar reference addition does
not promise field-path selection from an expression reference.

#### Mixed numeric and nullable expression typing

The reproduced mypy failure for mixed integer/float operands is fixed. The reproducer has moved
into the positive `mixednumeric.py` consumer, and its checklist row now passes authoring.
Both checkers preserve integer-only addition/subtraction/multiplication as `Expr[int]`, and
promote to `Expr[float]` when a leading operand establishes floating-point arithmetic. Division
continues to return `Expr[float]`.

An arbitrary heterogeneous variadic tail returns `Expr[int] | Expr[float]` rather than claiming
precision the standard overloads cannot infer. Direct computation registration accepts that
union and returns `Calculation[int | float]`. Reusing that numeric union as an arithmetic
operand follows the checkers' standard integer-to-float type promotion. This type-level widening
adds no conversion node,
changes no literal value, and supplies no execution behavior. The authored arithmetic contract
retains every original operand and its source/context dependencies.

Temporal addition and subtraction now accept the SDK's existing `Expr[str]` temporal/duration
values as well. They use the same canonical arithmetic nodes: the Engine checks that the first
operand is temporal and subsequent operands are durations. Strings are not advertised as
nominal temporal types, so format eligibility remains a canonical check.

All six comparison helpers accept mixed integer/float operands. Equality and inequality also
accept nullable/non-nullable values of the same type and explicit null operands. Incompatible
non-numeric domains remain rejected by the standard checkers. Format eligibility, omission and
canonical comparison semantics remain distinct from this Python value-compatibility contract.

Evidence includes precise `assert_type` checks in both mypy and Pyright, the public numeric and
nullable-context example, retained negative cases, and an author regression verifying the integer
and floating literal types remain unchanged in the snapshot. No checker rule is disabled.

### Operation, failure and emission authoring pass

The public [operation matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/operationmatrix.py)
records absent/input-only/output-only/two-port contracts, schema and scalar results, arrays,
authored field inputs, all operation roles, metadata, authentication/execution settings, effects,
policy requirements, checks, scopes, idempotency, cache invalidation, failure payloads/profiles,
feature failure defaults and typed emissions. These settings remain independent promises.
Neither registration, a role, a failure profile nor a transport declaration provides an
implementation or grants access. Reads/mutations and interface facets are inventoried in their
own subsequent sections rather than being claimed complete here.

A consumer typing regression showed `Operation.invalidates(...)` incorrectly required every
target to share the source operation's input/output types. Invalidation identifies registered
operations; it does not call or bind their ports. It now accepts distinct operation port shapes
through a typed operation-reference contract, while runtime checks still reject unregistered
operations and other declaration kinds. Canonical invalidation references are unchanged.

`Operation.emits(...)` also accepts heterogeneous event payload declarations. The event handle
is covariant in its payload because its public builder methods do not consume payload values
after construction. Actual `emission(event, value)` bindings retain their separate typed value
contract; schema events still reject scalar payloads. No payload coercion or event delivery is
inferred by listing an event.

| Public API                                                | Canonical destination                                        | Defaults and checks                                                                           | Evidence                                                                                               |
| --------------------------------------------------------- | ------------------------------------------------------------ | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `Operation.invalidates(*operations)`                      | Existing execution invalidation references                   | Registered operation targets; no port matching, cache creation, effects or provision inferred | Different schema/scalar/array target example, ownership regression and invalid declaration typing case |
| `FailureProfile`, feature/operation failure configuration | Existing HTTP/database failure mappings and feature defaults | Explicit profiles and targets; payload schemas/properties remain authored declarations        | Operation matrix with scalar/schema failure payloads and explicit database constraint mapping          |
| `Emission.input/output/policy/literal/object`             | Existing operation emission bindings                         | Directional ports, explicit payload fields and policy slots; no executable listener           | Input/scalar/schema/array/object/policy/literal matrix variants                                        |

The finite checklist records these variants separately. Baseline coverage guards keep query,
mutation and facet methods explicitly assigned to their owning later sections. This is authoring
coverage; compilation status remains unchecked until the second pass.

### Read, query and mutation authoring pass

The finite checklist now links public examples for parameters, supported comparisons, enum/scalar
constants, null checks, explicit shapes, scalar/object computations, read rules, forward/reverse
navigation, filtered counts, ordering, both pagination styles, zero-or-one reads and operation
input/policy bindings. The existing TypeScript `input(schema)` and `queryFromInput` conveniences
map to explicit Python `Parameters` declarations and typed `bind(parameter, input_field)` calls;
these author the parameter/binding meaning without silently flattening operation contracts.
Stored-read operators remain the existing equal/order/prefix vocabulary. Field-query filter
capabilities are a separate contract, not additional stored-read predicate operators.

A reproduced typing gap allowed numeric prefix predicates. Prefix comparisons now require string
query values and string arguments, including nullable string fields; the other comparisons retain
value-compatible parameter typing. Canonical property-format eligibility remains an Engine check.
The negative consumer suite records numeric prefix rejection in both standard checkers.

The public [read envelope](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/readenvelope.py)
example maps result members through authored output fields:

```python
List.query(
    Rows,
    bind(Search.title, List.input.field(SearchInput.title)),
    bind(Search.limit, List.input.field(SearchInput.limit)),
    bind(Search.offset, List.input.field(SearchInput.offset)),
    envelope=Read.Envelope(rows=Page.items, total=Page.count, limit=Page.size, offset=Page.start),
)
```

`Read.Envelope` is immutable author configuration. It lowers only to existing operation-query
envelope members (`rows`, `total`, `limit`, `offset`); it does not create schemas, rename output
fields, provide implementations, grant access or infer effects. Metadata-only mappings are allowed.
Row targets are structured scalar/nullable/array fields; total/limit/offset targets are integer
fields. Query cardinality and result-shape compatibility remain canonical checks. Only schema
output ports accept an envelope. Author checks reject foreign output fields, duplicates and empty
mappings, and failed configuration leaves the previous query binding intact.

The focused [mutation matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/mutationmatrix.py)
covers create/update/delete/soft-delete, selection, explicit assignments, returning schemas and
projections, return envelopes and missing failures. Named `Input` value-port declarations avoid
claiming support for nested mutation input paths. Assignments include input/policy values, literals,
UUID/current-instant generation, field defaults and increments. Store effects and participation
are explicit; policies remain contracts rather than executable authorization. Workspace selection
is authored explicitly alongside record identity, not inferred from requiring a policy.

| Public API                                                    | Canonical destination                  | Defaults/checks                                                                              | Evidence                                                                                  |
| ------------------------------------------------------------- | -------------------------------------- | -------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `Read.Envelope` and `Operation.query(envelope=...)`           | Existing operation query envelope      | Explicit output field mapping; typed metadata; schema-output ownership; no inferred behavior | Public page example, typing cases, duplicate/ownership/failed-configuration regressions   |
| `QueryValue.compare("prefix", argument)`                      | Existing query comparison              | String-domain typing; canonical eligibility remains separate                                 | Query matrix and marked numeric-prefix failure                                            |
| `Read` shapes, navigation, rules, computations and pagination | Existing read query contracts          | Explicit parameters, result shapes, contexts and field handles                               | Reporting/query/navigation/object-computation examples and retained ownership/scope tests |
| `Mutation` and typed assignments                              | Existing mutation/assignment contracts | Explicit target, selection, values, returning and failure; no nested path workaround         | Mutation matrix; existing assignment ownership/type regressions                           |

These are authoring results. The compilation checklist stays unchecked until the second pass;
semantic correctness, backend enforcement and generated applications remain separate follow-up work.

### Transaction authoring matrix and precise limits

The public [transaction matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/transactionmatrix.py)
exercises absent inputs/outputs on operation callees, scalar/schema/composite/array results,
schema and named value-port inputs, field and whole-object bindings, explicit policy values,
guards, computation evaluation, one-arm branches, savepoint recovery, all isolation choices,
read-only requests and explicit store overrides. Existing construction/control-flow/projection
examples retain broader literal, both-arm, whole-projection and guaranteed-array path coverage.

A nested source value can be selected through transaction values and explicitly bound into a
separately authored value-port operation. This keeps the callee's declared contract visible;
the SDK does not flatten an operation's schema input into newly manufactured ports. Top-level
schema input fields also work directly in mutations, including nullable and array values.
The mutation example now shows both forms.

The direct assignment API now accepts null and compatible present values for nullable targets.
Required fields still reject null in both checkers. `default_assignment(field)` retains a typed
reference to its intended target: binding it to a different field is rejected before lowering,
rather than silently applying that other field's default. This witness stays inside the adapter;
canonical default assignment serialization is unchanged.

The checklist now has a typed limitation ledger with reproducible cases:

| Limit                              | Existing restriction / diagnostic                                                                                                                                                                                                                 | Consequence                                                                                                                                     |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Deeper direct mutation input paths | Input references carry a top-level field, not a general path; `InputField` metadata is not a nested selector. The marked consumer reports `FieldInfo not callable`; the runnable Python probe raises `TypeError: 'Field' object is not callable`. | Review an in-place path extension separately. Do not encode dotted names as paths or silently manufacture ports.                                |
| Transaction root value kinds       | The existing transaction contract requires schema input/output references and a result. Native capture reports `transaction_query requires input, output and steps`; both checkers reject scalar-property roots and omitted roots.                | This does not restrict absent/scalar/array operation callees. No automatic wrapper schema is supplied.                                          |
| Record/tuple path traversal        | Existing Engine path resolution traverses named schemas/composites and guaranteed array positions; record/tuple probes raise `value binding path does not traverse a named object`.                                                               | Whole values remain supported. Broader paths need separately reviewed type/presence semantics; wire syntax alone is not implementation support. |

The focused path-limit regression invokes the existing canonical resolver on independent retained
construction declarations. It establishes that precise restriction, not general Engine acceptance
or completion of the compiler subprocess pass. These limitations do not excuse missing supported
implementation, and they introduce no new IR family or semantic extension.

### Composition scope facets and authoring evidence

The production public application contract now accepts an authored facet declaration:

```python
from dryv.author.app import App, Facets
from dryv.author.http import Scope

api = App("api").facets(Facets(http=Scope("/api")))
```

Group facets accept the same HTTP scope alongside their separate storage scope. Domain imports
`app.Facets` and `http.Scope` are the same contracts exposed as `dryv.AppFacets` and
`dryv.HttpScope` by the complete facade. Scope roots are explicit absolute paths; query/fragment
syntax, empty path segments and trailing slashes other than `/` are rejected. This configuration
lowers only to existing scope HTTP facets. It does not grant store access, provide operations,
attach policies, change operation ports or execute handlers.

Snapshot-local store defaults preserve the group's HTTP facet instead of replacing it with
storage configuration. Regression evidence covers a default store, no store, partial namespace
configuration, repeated snapshots and removing configuration. The focused composition matrix
also exercises feature-owned declaration kinds, explicit parent composition, app policies,
provider/consumer wiring, shared store identities and project info. Group-owned applications
and coordinated application consumers retain their separate examples. Parent references must
be explicitly composed; a reference alone does not add a group to the application.

These are authoring/capture results. Actual subprocess compilation remains the second pass in
the finite capability ledger; no new IR semantics or end-to-end acceptance claim is implied.

### Typed nested workflow correlation

`Wait.match(field, source)` retains its top-level meaning. An explicit `within` argument now
supports nested payload paths using the same canonical `WaitCorrelationState.event_path`:

```python
wait.match(
    Details.key,
    workflow.input(Inputs.key),
    within=wait.payload().field(Message.details),
)
```

The field handle anchors the scalar value type in both checkers. The prefix must have a named
schema value type. Field ownership is checked against that named object, and fresh workflow
lowering verifies that the prefix comes from the receiving wait's payload. A matching object
shape from another wait or a workflow input is insufficient. Duplicate resolved correlation
paths are rejected. No context/path strings, flattened schemas or new IR contracts are added.

The focused workflow matrix covers event payload kinds and roles, operation/workflow
listeners, scalar/schema/absent ports, metadata, policy-guarded transitions and nested
correlation. Existing approval, nested-compensation, parallel join and guaranteed array-path
examples remain separate consumers. Event listeners now statically accept registered operation
contracts or workflow declarations; unrelated declarations remain runtime kind errors as well.
These contracts supply neither event delivery nor a running workflow implementation.

### Complete interface and interaction authoring consumers

The focused interface matrix exercises every supported HTTP method, named and whole-schema
input sources, form/multipart mappings, response representations, static and schema-field
headers, failure mappings, WebSocket, RPC and interval/daily schedules. Responses retain
validated integer statuses alongside `HTTPStatus` values. RPC method omission and schedule
defaults retain their existing meaning; no facet supplies an implementation or app access.

The interaction matrix exercises typed view contexts, all surface/view kinds, presentation
layouts, collection flows, invocation emphasis, navigation and all theme token kinds. Surface,
view, part and theme metadata now expose the existing tags/explanations contracts through
public methods. Fresh lowering copies part metadata without retaining a previous snapshot.

Nested part selections use tuples of field handles:

```python
Present(Get.output).select((Message.details, Details.title))
Collect(Update.input).select((Message.details, Details.title)).bind(
    Details.key, view.context(Context.key), within=(Message.details,)
)
```

These lower to existing selection and collect-context target paths. Each hop checks named
field ownership; array traversal is rejected by the existing interaction path contract. The
final field in a context binding anchors its value type for both checkers. Selections do not
create inferred Python attributes. View contexts themselves remain named values: canonical
`ViewContextRefState` has no subfield path, so deeper context-source access is not advertised.
No flattened input or synthetic schema is introduced. Role and mode values remain explicit,
and aliases resolve authored tokens with ownership/cycle checks instead of guessing values.

### Retained baseline reconciliation

The finite checklist now maps every retained official entrypoint to its owning public behavior
example. Raw references, state serializers, registration helpers and exported typing support are
adapter concerns rather than separate authoring features or a promise of callable compatibility
APIs. Domain guards retain their original obligations, and the complete-baseline guard rejects
missing and unknown entrypoint names. Equivalent syntax shares capability evidence.

The reconciliation found two public authoring gaps: relation typing omitted `one-to-many` and
`many-to-many`, and pure primitive type nodes had no public constructor. The relation API now
covers all four existing cardinalities, with typed lifecycle vocabulary. `Type.string()`,
`Type.number()` and `Type.boolean()` produce existing primitive expression nodes; they do not
register or invent named properties. Regressions first reproduce the missing methods and
checker failures, then inspect authored contracts. The relation matrix declares reference
contracts without promising physical database enforcement.

The rule-equivalence consumer writes membership, inclusive ranges, implication, null groups,
exclusive/at-most/at-least-one rules and ordering using existing typed expression operators.
These are explicit equivalents of the TypeScript conveniences, with no new IR nodes or alias
API. The retained pure-type usage-default restriction has a runnable TypeScript reproducer:
value defaults cannot occupy a pure type-expression position. Python field defaults and
explicit object omission remain supported; no default is silently discarded.

## Scoped authentication requirements

`App.authenticated(value=True)` and `Group.authenticated(value=True)` are explicit author-only
default declarations. `Operation.authenticated` remains the final override. Resolution follows
operation → nearest group/parent → composing app → existing false fallback. Boolean arguments
are strict; omission is distinct from explicit false. This does not add a facet or change the IR:
the result is the existing operation `access.authenticated` field. It declares a requirement,
not an executable authentication mechanism or a policy grant.

Shared operation identities cannot have different canonical requirements in different apps.
Conflicting app interpretations fail only where a non-overridden operation needs resolution;
explicit group or operation declarations resolve the ambiguity. Consumption supplies no default.
Each capture replaces operation access in fresh state and leaves source declarations untouched.
The focused `authentication.py` proof, author precedence/isolation regressions, compiler subprocess
comparison against independent per-operation declarations, and consumer typing cases cover this
API. Existing SourceIt canonical fixtures and generation outputs are the real-project baseline.
SourceIt adoption requires an SDK revision containing this feature; its pinned vendor source must
not be silently patched or switched to an unpublished dependency.

## Property families and normalization (2026-12-09)

The approved family syntax uses `@group.property("Name") class Name(Property[str])`,
a `base` specification, and alternatives such as `allowEmpty = base.derive().length(min=0)`.
`Field(Name)` selects the base; `Field(Name.allowEmpty)` selects its independently registered
property. String, number, temporal and enum builders retain their specific method sets through
`derive()` and metadata modifiers. The decorator preserves class identity and typed member descriptors return ordinary
property handles. Class inheritance is deliberately unsupported in this addition.

The author resolves complete alternative contracts before capture. It does not add a family
registry or ask consumers to resolve patches. Bound and pattern components distinguish an
omitted argument (retain) from explicit `None` (clear). Canonical alternatives have identities
such as `shared.Name.allowEmpty`, retaining `shared` as their explicit owning group.
`derive(name="PositiveCount")` supplies an independent stable local identity.

The existing `v1alpha1` string contract gains optional `normalization: { trim: true }` on
text properties, with the [fixed whitespace semantics](../../documentation/reference/ir/properties.md#text-normalization).
This is a reviewed in-place contract addition. No new contract family or runtime validator is
introduced. Packs remain responsible for whether and how generated applications apply it.
Sourceit's active contracts and all pack implementations remain unchanged.

| Public API                                       | Owner and canonical destination                               | Defaults and checks                                                                          | Regression evidence                                                                         |
| ------------------------------------------------ | ------------------------------------------------------------- | -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| `@group.property(name)` / `Property[T]` / `base` | Author → existing property registries                         | Explicit name, required base, class type preserved; reject inheritance, reuse and collisions | Author family tests and positive/invalid consumer checks                                    |
| `base.derive(name=...)`                          | Author → complete ordinary property declarations              | Immutable copy, inherited settings, inferred dotted member identity unless explicitly named  | Bound clearing, pattern preservation, feature ownership, snapshot and collision regressions |
| `Field(Family)` / `Field(Family.member)`         | Author → field property reference                             | Same scalar type; omission/nullability remain usage                                          | Both checkers and independent explicit-declaration subprocess digest comparison             |
| `Normalize.trim()` / `normalize(None)`           | Author/compiler → StringProperty.normalization → pack context | Opt-in, text only, explicit clearing; Engine checks structure and never executes the rule    | Subprocess capture, Engine invalid shapes, bounded context projection                       |

The [complete consumer example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/propertyfamilies.py)
includes string and numeric alternatives. The existing union-member `Variant` remains distinct
and unchanged. No standalone `Property.Variant` API was added.
