# Python authoring: verification and remaining work

Reviewed on **2026-12-09**, on `develop`.

## Current goal and phase

The user narrowed this goal after the rewrite checkpoint: first make every retained supported
feature authorable through public `dryv.author`, then check actual subprocess compilation for
those same examples. Semantic IR correctness, independent parity, Engine/backend acceptance,
installed artifacts and generation belong to a later verification task. The older verification
and coarse coverage reports below are historical evidence, not completion gates for this goal.

Baseline `9673f42`, namespace migration `7425be0`, examples `716360b` and production rewrite
checkpoint `f651922` are committed. The production implementation is no longer uncommitted.

The [concrete checklist](authoring_checklist.json) records examples, public calls, declaration
names and separate authoring/compilation results. Its property section maps all 192 retained
Python/TypeScript property factory entrypoints, sharing examples for equivalent syntax.
Sections 1–5 have public examples and baseline entrypoint mappings. The operation, failure and
emission pass has concrete evidence; read/query/mutation coverage is being reviewed, while
transaction variants now have a matrix; composition registration and wiring are mapped, while events/workflow, interface and interaction/theme variants now have focused evidence. The final baseline reconciliation still needs to account for support exports and convenience syntax across all twelve sections. This is
not a claim of complete coverage.
Missing code must be established by a reproducer rather than inferred from coarse totals.

The current property checklist has 125 authoring declarations passing capture checks and
192 retained factory entrypoints mapped. This is not a count of distinct semantic features.
The latest proof suite passes 769 tests; both checkers reject all 211 marked-invalid lines.
All five component Python typechecks and import checks pass; author package tests: 106, compiler: 74.
The concrete checklist now has 60 field declarations passing author-only checks, alongside
the 125 property declarations and 44 schema/projection/consumer cases. Compilation remains a
separate unchecked pass. The storage pass now includes explicit index options and query-backed views in
[storage contracts](capability_examples/storagecontracts.py). Views lower independently of table
storage; defaults do not create a physical storage facet or access grant. Six concrete rows are
added for these behaviors. The [storage variants](capability_examples/storagevariants.py) add hooks, constraints, nested
partitioning, range series and store overrides. Every retained storage entrypoint now maps to
public authoring evidence; compilation remains unchecked.

The expression pass adds [expressionmatrix.py](capability_examples/expressionmatrix.py): symbolic
current time, explicit durations, temporal conversions, registered operand references, variadic
arithmetic, comparisons/logic, contextual computations, spatial calculations and policy roles.
The matrix now also includes typed container literals, contextual computation references and
expression metadata. Nested literal contents are validated at runtime; dynamic objects promise
no inferred schema fields. Remaining computation consumers are checked in their owning sections.
The mixed numeric mypy defect is fixed and the reproducer is now a positive
[mixed numeric consumer](capability_examples/mixednumeric.py). Both checkers preserve homogeneous
integer types and accept supported mixed operands, nullable equality and explicit null checks.
An arbitrary heterogeneous variadic tail retains a numeric union instead of guessing precision.

The [operation matrix](capability_examples/operationmatrix.py) now exercises public contracts,
execution settings, failures/profiles and typed emissions. Its cache invalidation example exposed
and fixed a typing restriction that incorrectly required matching port shapes on its targets.
Read/mutation bindings and interface facets remain assigned to their later owning sections.

The read/query/mutation pass adds [read envelopes](capability_examples/readenvelope.py),
[relationship navigation](capability_examples/readnavigation.py), and an explicit
[mutation matrix](capability_examples/mutationmatrix.py), alongside the existing reporting,
query, lookup and computation examples. Typed envelope mappings use output field handles; numeric
prefix predicates are rejected by both checkers. Compilation remains a later pass.

The [transaction matrix](capability_examples/transactionmatrix.py) now covers call/result port
variants, nested typed sources, policies, guards, evaluation, branches, savepoints and isolation.
The typed limitation ledger records deeper direct mutation input paths, schema-only transaction
roots and record/tuple path traversal with exact reproducers. Nullable mutation assignments and
same-target default assignment ownership have dedicated regressions.

The field pass adds [field contracts](capability_examples/fieldcontracts.py): explicit value,
resolve and options sources; current/sibling input bindings; deferred operation references;
related/reverse fields; deferred relationships; presence/default/mutation/policy/query metadata;
geometry variants, generated spatial fields, calculated/structured defaults, and query selection
modes. `Selection`/`query.select` retains explicit default/optional/never choices without changing
field presence, sensitivity, policies or persistence. The new `DeferredRelationState` author DTO mirrors
the already-existing canonical deferred relationship; the closed snapshot decoder includes it.
No IR extension is introduced. Input/output direction, explicit field value typing and capture
reachability remain separate from canonical source eligibility and related-navigation checks.

The [schema/projection example](capability_examples/schemacontracts.py) adds multi-level abstract
inheritance, all schema roles and projection purposes, explicit metadata/examples, pick/omit/rename,
policy and usage overrides, opaque projection consumers and typed query-result selection paths.
`schema.helpers.Array` replaces serialized state in public array usage. Query result paths resolve
against current read metadata during fresh capture.

The [catalog consumer](../../../../source/plugins/authoring/python/compiler/tests/fixtures/catalog_app.py)
now uses public imports only. Its native predecessor is preserved as `catalog_reference.py` for
the later semantic verification task. It retains 15 schema identities, nine operations, a workflow
and discovery view. The explicit reusable quantity value, automatic storage identity and explicit
index defaults can change structural IR; no semantic digest equivalence is claimed at this stage.

The [property matrix](capability_examples/propertymatrix.py) exercises all 31 string formats,
numeric presets and constraints, temporal kinds and rules, scalar literals, enum metadata,
composites, records, tuples and generic type expressions. The separate
[choice example](capability_examples/choice.py) covers named discriminated unions.
Author-only tests capture examples without invoking the compiler or Engine. Compilation stays
"not checked" in this checklist until the second pass, even where earlier integration evidence
already exists.

This pass fixed concrete public authoring gaps: numeric score, bounded temporal past/future
rules, calculation-referenced temporal bounds, schema-valued records and tuples, and independent
identities when registering a reusable property specification. Temporal values remain Python
strings; property identities are not advertised as nominal Python types. Dynamically assembled
large tuples and generic applications do not promise inferred attributes.

## Historical verification baseline

| Check                       | Last verified result                                                                                       | What it establishes                                                                                   |
| --------------------------- | ---------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Production proof `check.py` | Passed checkpoint: 282 tests; positive mypy and Pyright checks; both rejected all 150 marked-invalid lines | Covered examples, ownership regressions, typing, subprocess capture and selected semantic comparisons |
| Repository `bun run check`  | Latest rewrite checkpoint passed; final acceptance verification still required                             | All tests, typechecks, imports, builds, docs and orchestration checks passed at this checkpoint       |
| Full inventory acceptance   | **Fails**, rechecked for this ledger                                                                       | 44 implemented, 424 missing and 34 partial review families; 458 require review or implementation      |

Passing regression checks do not establish complete official-SDK parity. Deliberately
invalid examples are expected rejections, not unexpected test failures. The latest full check passed during the production rewrite. Full capability acceptance remains
separate and unsuccessful; final verification must still run after the remaining implementation.

Reproduce from the repository root:

```bash
uv run --project source/plugins/authoring/python/compiler python sdk/_examples/proofs/python-authoring-collaboration/check.py
uv run --project source/plugins/authoring/python/compiler python sdk/_examples/proofs/python-authoring-collaboration/capability_inventory.py --require-complete
bun run check
```

The second command currently exits with status 1:

```text
44 implemented, 424 missing, 34 partial
Full acceptance is incomplete: 458 capability families need review or implementation.
```

The [entrypoint inventory](capabilities.json) and [semantic catalog](semantic_capabilities.json)
cover 1,650 exported surfaces grouped into 502 review families. These are **not 502 distinct
features**, and these counts are not a completion percentage. Aliases and support contracts
can share behavior; some implemented behavior still lacks a reviewed inventory mapping.
Many catalog descriptions remain generic and need capability-specific refinement. The specific restrictions below must not become an excuse to relabel unrelated missing work as
blocked. The coarse catalog still needs finer semantic review and implementation-evidence mapping.

## Production verification checkpoint

The typed implementation now lives under `dryv.author`, with domain contracts separated from
construction and snapshot infrastructure. Group, application and project construction have their
own modules. The compiler separates execution, closed-registry snapshot decoding, resolution,
lowering and protocol handling. No legacy aggregation facade or preview delegation is shipped.
Author and compiler source/tests have no type-checker suppressions. The current author package has 34 passing unit tests.

The installed-wheel matrix passes author-only typing with both checkers, compiler-only project
execution, Engine/API/Jinja component scenarios, all components together, resources and both
Engine/author installation and uninstallation orders. Its latest consumer adds typed read
bindings, query-derived schemas, array outputs, money, explicit null defaults, whole projection
transactions and nested compensation; twenty-seven invalid
lines are rejected by both installed-wheel checkers.

Additional independent TypeScript comparisons cover null default presence, tuple arities and array
cardinality, metadata ownership, enum member metadata, major/minor money units, schema invariants,
field-query wildcard expansion, operation read parameter/policy bindings, array outputs and
transaction array results. The [lookup example](capability_examples/lookup.py) passes actual
project-interpreter capture and Engine validation. Query-derived schema classes intentionally
promise no Python members for dynamic selections.

The latest full `bun run check` passed formatting, tests, typechecks, imports, builds, package
smoke checks, documentation checks and orchestration. This includes 1,133 Engine tests (two
external cases skipped), 126 API tests, 71 compiler tests, 33 author tests, 27 Jinja tests and
204 proof tests. Earlier formatting and API stdio failures are resolved in the current tree.
Full capability acceptance and the signed rewrite commit remain pending.

## Known rejected or unsupported declarations

| Case                                                               | Current behavior and consequence                                                                                                                                                                                                                             | Required follow-up / owner                                                                                                                                            |
| ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Explicit `Field(Text).nullable().default(None)`                    | **Resolved without an IR change.** Snapshot contracts preserve authored default presence; lowering emits explicit null. Existing Engine canonical wrappers distinguish it from omission.                                                                     | Retain omitted/null/literal subprocess and independent TypeScript parity regressions.                                                                                 |
| `Field(Text).nullable().array()`                                   | Rejected to avoid advertising nullable elements when field nullability applies to the whole array. Use `.array().nullable()` for a nullable array; nested `Type` expressions describe nullable elements.                                                     | Author: settle modifier typing and projection of an already-nullable source into an array. Static rejection is not equally precise in both checkers.                  |
| Builder-created `ProjectionSchema` in transaction bindings/results | Whole-value transaction inputs, operation calls and results are supported. Builder handles remain opaque: field-by-field bindings and inferred attributes are not advertised.                                                                                | Author: retain whole-value identity/scope checks and independent TypeScript parity. Separately review explicit typed member selection for dynamic projections.        |
| Nested direct mutation input assignments                           | Existing direct assignment references lack field paths. Top-level fields and whole-schema references are supported; transaction values have a different path contract.                                                                                       | Author/Compiler: reproduce each unsupported mapping and document an explicit proposal. Do not flatten inputs or silently introduce IR members.                        |
| Named structured-value paths                                       | Present named schema/composite paths now preserve types across expressions, transactions, operation/computation results, workflows and event payloads. Optional traversal is rejected at capture; nullable and array traversal is rejected by both checkers. | Remaining: optional/null-safe expression design and dynamic generic/record structures without named class metadata; guaranteed field-array indexing is covered below. |
| Cross-schema storage `same`                                        | Preview rejects this use; use a field relation plus storage `references(..., match=...)`. The current Engine `same-as` validation must not be treated as proof of cross-schema enforcement.                                                                  | Author/Engine: retain the distinction between application relations and storage constraints; investigate broader validation separately.                               |
| Task dependency DAG / self-edge prevention                         | The example does not establish either guarantee. An acyclic task-parent tree is a different constraint.                                                                                                                                                      | Engine: a separately reviewed semantic proposal is needed for unsupported graph guarantees.                                                                           |
| Multi-field `Output` marker                                        | Removed from prototype public imports because it had no usable supported contract. Use an explicit schema/property output or no output.                                                                                                                      | Author: review any future structured port contract separately; production consumers have not been migrated or removed.                                                |

Composite values also deliberately reject schema-only facets, relationships, defaults,
mutation modes, field policies/query configuration and projected members rather than losing
them during lowering. This is a capability boundary, not permission to silently discard meaning.

Representative reproductions live in [completion tests](tests/test_completion.py),
[valid typing cases](tests/typing_valid.py), [invalid typing cases](tests/typing_invalid.py),
and the existing capability tests. In particular, the completion
tests cover explicit null-default information loss, composite rejection, scalar transaction
results, deep schema paths, compensation reuse and typed storage hooks.

## Historical broad verification questions (separate follow-up)

This older broad verification table is retained for the later semantic/end-to-end task, not as
the active authoring/compilation checklist. Several implementation gaps listed here have since been
closed; use the concrete checklist and current phase above for current acceptance.

“Available” below means working examples or selected regressions exist. It does not mean
every official variant or public symbol has been accepted.

| Domain                          | Available evidence                                                                                                                                        | Still required before claiming complete coverage                                                                                                                                                                                                                                                                |
| ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Types and properties            | [Advanced values](capability_examples/advanced.py); selected official Python digests; generic arity/free-parameter checks                                 | All numeric/temporal format and constraint variants; complete union/discriminant evidence; complete union arities; generic composition and nested modifier cases. Dynamic structures must not promise inferred attributes. Temporal values currently remain strings.                                            |
| Fields, schemas, projections    | Class inheritance, local hooks, ownership, explicit projection purposes, class and selection-builder forms                                                | Complete generation/source/reverse-field families, storage views; exhaustive intrinsic geometry/dynamic/unknown usage combinations; inherited and context-rich invariant combinations; nested query-result schemas; all projection eligibility/policy/usage combinations and nullable-source collection typing. |
| Storage                         | Store defaults, identity, references, partitioning examples and typed change-source hooks                                                                 | Exhaustive index predicates/options, partition variants, hook timing/coverage/bindings, descriptions and backend planning/enforcement evidence. A valid canonical declaration is not proof that a backend enforces it.                                                                                          |
| Expressions and policies        | Typed contexts, boolean rules, distinct computations and transaction evaluation                                                                           | Full temporal/spatial/arithmetic families, computation value combinations, required/provided policy contexts and all rule-binding ownership cases.                                                                                                                                                              |
| Operations, failures, mutations | Absent ports, directional bindings, explicit effects, failure payloads/defaults, selected mutations and scalar transaction calls                          | Complete execution settings, failure profiles/database mappings, query result envelopes and nested query-result schema bindings and mutation variants; dynamic projection member selection and exhaustive branch/savepoint/evaluation evidence.                                                                 |
| Reads and queries               | [Reporting](capability_examples/reporting.py); typed parameters, filters, ordering, both pagination styles, counts, computed and related selections       | Complete operator/type matrix, operation parameter/policy bindings, optionality/completeness checks across variants, deep/composite shapes and forward/reverse computed selections. Field-query `CONTAINS` does not imply stored-read predicates support it.                                                    |
| Composition                     | Coordinated project parity, store resolution, feature-owned declarations and failure defaults                                                             | Every feature-owned variant, metadata, execution/destinations, consumption/provision/policy combinations; all cross-app/reachability and failed-capture cases.                                                                                                                                                  |
| Workflows                       | [Approval](capability_examples/approval.py); basic independent SDK digests; waits, correlation, timeout, nested calls, compensation and parallel branches | Complete first-success/race/join output aggregation, array indexing, optional/null-safe navigation, cancellation/failure variants and metadata; full forward-reference and application-isolation evidence.                                                                                                      |
| Interfaces                      | Explicit HTTP mappings and selected non-JSON, WebSocket, RPC and schedule examples                                                                        | Exhaustive headers/cookies/form/multipart/representation/failure mappings, metadata and execution configuration. Each must preserve operation contracts and grant no implementation or access.                                                                                                                  |
| Interaction and themes          | [Interaction](capability_examples/interaction.py); list/detail/edit flow; theme parity; alias ownership/cycles and long-chain author lowering             | Complete part/view/context ownership, nested selectors, forward presentation references, all metadata/role/mode/token variants and app attachment. Long author-side alias chains do not establish Engine/backend depth support. Singular enum namespaces remain incomplete in these domains.                    |

Across all domains, finish the reference-taking/public-symbol audit, including remaining raw reference/state exposure
and configuration choices. Selected raw constructors have been sealed, not every public path. Read-only state or inherited SDK methods are not
evidence of a redesigned public capability. Every supported variant needs an example,
typing results where applicable, ownership/reachability checks, fresh/repeated/failed capture
tests and independent canonical evidence. Existing coverage tests check mapping/evidence
presence; they cannot prove that each evidence claim is semantically sufficient.

## Evidence to retain for migration planning

- The focused collaboration example and the complete coordinated main/reporting comparison
  against the **unchanged** TypeScript project.
- Actual Python subprocess capture and Engine validation for the advanced, reporting,
  approval and interaction entrypoints; repeat compilation and source-origin regressions.
- Independent Python/TypeScript comparisons for selected reads, workflows and themes;
  official Python comparisons for values/generics, hooks, feature ownership, failure payloads
  and scalar transaction results. These are selected comparisons, not blanket domain parity.
- Both import choices: small domain imports and the complete `from dryv.author import dryv`
  facade must use identical contracts and canonical lowering.
- Explicit defaults and ownership: storage selection must not introduce persistence, access,
  authorization, effects, participation or stronger isolation. Compare effective store placement
  when intentional group-facet structure changes prevent whole-IR digest equality.

## Remaining production acceptance

1. Refine the retained catalog into reviewed semantic capabilities, with variant-specific evidence.
   Close supported missing/partial items and give genuine blockers reproducible diagnostics.
   Do not count exported DTOs or aliases as separate behavioral features.
2. Finish actual API gaps: complete read/query variants, dynamic structured paths,
   and remaining interface/interaction/theme variants.
   Optional/null-safe expression navigation needs an explicit Author design within existing IR.
3. Finish the public-reference/constructor audit and production consumer migration. Independent
   native declarations remain baseline fixtures, never an alternate public API.
4. Rerun complete acceptance, source/wheel consumer checks and repository validation against the
   final tree. Create the signed rewrite commit only after those requirements succeed.

The package split, native namespace migration, production example migration and explicit-null
preservation are implemented. Their existence does not close the missing capabilities above.
Engine inheritance validation retains its 64-level guard. Policies, handlers, persistence execution,
workflow execution and UI rendering remain downstream responsibilities. The rewrite remains
uncommitted; no push or publication is authorized.

## Further production findings

- Numeric custom formats preserve integer/float value types and validate money unit constraints.
- Discriminated unions accept named `Variant` references for arbitrary supported arity; generic
  union bodies use `Type.union`. The [choice example](capability_examples/choice.py) passes real
  subprocess/Engine validation and independent TypeScript comparison. Dynamic alternatives do
  not promise generated Python members.
- Intrinsic fields now expose `Field.unknown`, `Field.dynamic` and typed geometry configuration,
  with named GeoJSON value contracts. Their canonical declarations do not create properties.
- Generated arithmetic columns remain **Engine-restricted**: `ir.schema.generated_expression`
  requires a spatial function of a base geometry field. Spatial area/centroid/envelope parity, nullable variants and
  author source-identity checks are covered.
- Field explanation copies formerly shared a mutable list. A failing regression reproduced it;
  fresh field specifications now isolate metadata, including inherited and modified descriptors.
- Transaction values, bindings/results and workflow values now reject raw-state public construction;
  their typed factories retain schema identity and scope checks. Author regressions reproduced
  the raw-constructor bypass before the fix. Other public contracts still require the final audit;
  export coverage alone does not prove that every constructor has been hardened.
- Builder projection transactions now pass whole values without fabricated members. Independent
  TypeScript parity, real subprocess compilation, both typing checkers and failed-capture recovery
  are covered by `tests/test_projection_transactions.py`.
- Nested workflow steps now support explicit compensation calls, with dedicated ownership,
  complete input bindings, foreign-scope rejection and snapshot recovery. See the runnable
  `capability_examples/nestedcompensation.py` and independent TypeScript fixture.

### Read computation ownership checkpoint

A reproduced defect allowed computed selections and read rules authored against one schema to
be rebound to a different schema with matching field names. The author now retains computation
context/source metadata and checks record/schema ancestry plus spatial field identities before
lowering. Base-schema contexts remain usable by descendants. The focused
`capability_examples/readownership.py` example passes both checkers, independent TypeScript
digest comparison, actual project-interpreter compilation and Engine validation. Scalar/property
computed outputs now include schema/projection results with their own evidence below. Broader
query variants remain unaccepted rather than being counted by the same regression.

### Named structured-value checkpoint

The [structured example](capability_examples/structured.py) now uses production `dryv.author`
to traverse request → account → address → country. Address/country are named composite
properties, never extra schemas or executable records. Author-only class metadata survives
property/field modifiers and projection/inheritance binding. Typed `ObjectValue` and `ObjectExpr`
handles remain subtypes of the general value/expression contracts; scalar and nullable results
do not advertise nested field access.

Independent TypeScript digest equality covers guards, nested operation-result paths, composite
transaction computation results, workflow outputs, event payload correlation and wait results.
Actual subprocess capture validates with the Engine. Foreign member owners and expired scopes
are rejected. Engine regressions reproduce `ir.query.invalid` and
`ir.workflow.source_path_invalid` with `binding paths cannot dereference optional or nullable values`.
Optional omission is checked at capture because it is distinct from the Python value type.
Optional/null-safe expression navigation remains an Author capability gap, not a claimed Engine
restriction; guaranteed field-array indexing is now covered below; dynamic structured shapes remain unfinished.

### Context reference and scope audit

Expression/computation captures now retain group-owned, author-only dependencies for declared
context members, authored field sources and computation outputs. Each snapshot validates them
against the complete composed graph before lowering. Missing schema registration remains deferred
until capture; adding the registration/group after a failed capture succeeds without cached state.
Callbacks reject symbols from a different context declaration, even when slot names match. Direct
context-free expression/calculation registration rejects hidden contextual values. Logical and
arithmetic composition preserve this provenance, and raw `Expr` construction can no longer erase it.
`tests/test_expression_ownership.py` reproduces each defect and checks recovery. No context class
or private shape metadata is serialized, and canonical IR remains unchanged.

The current full inventory gate still fails. Transaction call/branch/savepoint entries have been
reviewed individually. Guards, branches and savepoints now have independent control-flow evidence;
evaluation now includes schema/projection outputs with independent evidence below. Broader call
variants remain under review. A green unit test or support contract export is not full capability evidence.

### Transaction construction and control-flow checkpoint

[Construction](capability_examples/construction.py) explicitly distinguishes literal values
from schema-object bindings. `Transaction.literal` preserves scalar, nullable, array, tuple,
enum and record Python value types; canonical JSON compatibility and finite numbers are runtime
checks. `Transaction.object` validates class ownership, required members, duplicates and scope,
returning an opaque typed `Construction`. Whole-object forwarding and results do not fabricate
schemas or allow member navigation. Null values remain explicit canonical literals.

The complete construction digest matches independent native Python declarations. The TypeScript
comparison covers the shared subset. The preserved `construction-record-limitation.ts` fixture
reproduces an existing TypeScript lowering defect: a record literal is emitted as a schema-object
binding and Engine ingestion reports `value binding path does not traverse a named object`.
Python uses the existing canonical literal kind; this requires no IR change. A TypeScript author
fix must be separately reviewed rather than changing the comparison to conceal the defect.

[Control flow](capability_examples/controlflow.py) covers contextual guards, scalar evaluation,
both branch arms and savepoints with explicit recovery failures. It validates through the real
subprocess and Engine and matches independent TypeScript semantic digests. Failed child builders
expire child values without invalidating ancestors or later captures. The transaction implementation
now separates typed values/bindings from transaction construction in focused modules.

### Schema and projection computation checkpoint

The [object computation example](capability_examples/objectcomputation.py) covers property,
named-composite, schema-class and builder-projection outputs. Schema results use distinct typed
`ObjectComputation` handles; computed read members use `ObjectComputed`. No synthetic property or
schema is introduced. Opaque builder projection contexts use `slot(Selected)` and preserve exact
handle identity at capture. A reproduced ownership defect allowed same-shaped foreign projection
values to enter context bindings; the author now rejects it, while explicit class inheritance
remains accepted. Untyped callers cannot substitute boolean rule handles for computations.

The full example has independent TypeScript semantic digest equality, repeated snapshots and
actual subprocess/Engine validation. Missing schema registration remains deferred, and both
uncomposed-output and failed-registration captures recover after composition/registration.
Mypy and Pyright preserve output value types and reject wrong output types/declaration kinds.

Stored-read whole-root computations remain rejected by the Engine with `ir.query.invalid: stored
query expressions require local record fields`. Schema-valued local fields are supported. The
exact diagnostic is reproduced in `tests/test_object_computations.py`; broader whole-record
support needs a separately reviewed Engine proposal preserving sensitivity/read-policy protection.

The capability audit now accepts explicit semantic regrouping without dropping any frozen original
entrypoint. It checks discovery, mapping, duplicate variants, implemented-status consistency,
example existence and evidence function references. Transaction evaluation and computed selections
have separate reviewed semantic rows. Remaining mechanical buckets still need review; their counts
remain an audit-work list, not a percentage or a substitute for capability-specific acceptance.

### Join results and guaranteed array paths

The [join example](capability_examples/joins.py) covers two explicit result ports on an all-join
and a first-success result with one mapping per branch. Race-loss handling, failure/cancellation
and dedicated compensation remain explicit. The example matches independent TypeScript digests
and validates through the real subprocess and Engine. Regressions preserve missing-output and
foreign-branch Engine diagnostics, duplicate/reused-pair ownership checks, foreign workflow
rejection and failed-capture recovery. Workflow symbols now reject implicit Python truthiness.

Independent parity exposed a Python compiler ordering discrepancy: application execution workflow
selections retained authored order. Lowering now sorts canonical references, matching TypeScript;
reordering selected workflows no longer changes the digest or mutates registered state.

The [array example](capability_examples/arraypaths.py) supports `item(index)` on transaction and
workflow field arrays with an explicit canonical minimum. Named elements retain field navigation;
scalar elements retain value types. Nullable/optional arrays, unknown minima, negative/bool indexes
and indexes at/above the minimum are rejected. The Engine independently reproduces
`ir.query.invalid: array binding index must be guaranteed by canonical minimum length`.
Dynamic generic/record paths and type-expression array-property navigation remain separate gaps.

Current proof: 231 tests, positive checks in mypy/Pyright, all 145 marked-invalid lines rejected.
The latest wheel matrix includes schema/projection computations and typed array paths; 22 invalid
installed-consumer lines are rejected. Full capability acceptance still fails: 40 implemented,
426 missing and 34 partial review families. These are retained audit buckets, not feature counts.

### Stored-read operator and nullable parameter checkpoint

The [query matrix](capability_examples/querymatrix.py) covers all six canonical comparison
operators, nullable numeric operands, boolean/temporal parameters, Enum constants, optional
parameters and explicit unique zero-or-one cardinality. Independent TypeScript digests and actual
project-interpreter/Engine validation pass. Nullable operands no longer reject correctly typed
non-null parameter handles; incompatible field/argument types remain rejected by both checkers.
Enum constants retain their authored Enum type and lower to existing scalar literals. Non-finite
constants fail at capture. Raw query argument/value/predicate/order constructors are sealed after
a regression reproduced that bypass; author unit tests now total 34.

Engine regressions independently reject optional identity filters for zero-or-one claims and
prefix comparisons on temporal properties. Temporal parameter comparisons work, but temporal
literal constants remain restricted: `ir.query.invalid: constant '2026-01-01' is not a value of the
column's property`. This needs a separately reviewed Engine temporal-constant proposal; the author
does not change the property's canonical kind to hide it.

Latest source proof: 240 tests and 143 deliberately invalid lines, checked by both mypy and
Pyright. All five Python component source typechecks and imports pass. The latest wheel matrix
passes all components/install orders and rejects 26 invalid consumer lines in both checkers.
Full capability acceptance still fails: 44 implemented, 424 missing and 34 partial review families.
The primary compiler catalog fixture still uses the preserved native builders and needs migration
to public typed consumers; independent reference fixtures may retain native declarations solely
as baseline evidence. The final public-reference audit and remaining semantic coverage are open.

### Group applications, behavior metadata and reusable invariants

`Group.application(name)` returns a typed `App` with canonical group ownership. A new iterative
capture graph includes reachable applications, their explicit groups and authored stores exactly
once. Project defaults apply to reachable children but do not survive a later plain-app capture.
Group apps cannot also become root applications or silently accept document-only `info(...)`.
Independent TypeScript parity, actual subprocess validation, conflicting identities/defaults,
recursive composition and failed-capture recovery are covered by `tests/test_group_applications.py`.

An installed-wheel integration failure exposed the compiler treating exported child applications
as independent roots. Both the local entrypoint loader and packaged bootstrap now use one Author
root-selection helper. Root aliases remain deduplicated and multiple real roots remain errors.
The richer compiler-only wheel smoke captures group apps and reusable invariants and compiles them
without Engine; the all-components scenario additionally validates the result with installed Engine.

Policy/failure/event description, tags and explanations now have typed public methods.
`policy.role` exports closed enum values such as `AUTHORIZATION`; the complete facade exposes the
same `PolicyRole`. Metadata preserves ownership and detached snapshots and supplies no access or
implementation. The [metadata example](capability_examples/behavior_metadata.py) has independent
TypeScript/subprocess evidence.

The [reusable invariant example](capability_examples/invariantshape.py) uses an explicitly authored
composite property as the existing invariant `value` context. Each target schema must satisfy
canonical member references, required presence, nullability and collection bounds. Extra fields or
stronger bounds are allowed. This does not synthesize schemas or change inheritance; transaction,
workflow and read-record handles retain their existing nominal ownership checks. Thirteen
regressions cover compatible schemas, incompatible fields, cardinality, snapshots and independent
TypeScript/subprocess/Engine validation.

Latest proof: 268 tests, positive checks and all 145 intended-invalid lines rejected by both mypy
and Pyright. Author unit tests: 34; compiler unit tests: 71. Source component type/import checks pass.
The richer wheel matrix passes all component/order scenarios with 27 invalid installed-consumer
lines rejected by both checkers. Full capability acceptance remains incomplete: 43 implemented,
425 missing and 34 partial review families. The new full repository check passed after this graph/bootstrap/invariant stage. An introduced
conflicting-group diagnostic regression and a formatting finding were corrected before that successful run.

The catalog fixture migration remains open. Concrete next gaps include selectively authoring the
full field-query operator vocabulary (the current typed subset plus ALL is insufficient), preserving
explicit canonical enum member names, and policy rule-context ownership/deferred registration.
The original catalog must remain an independent native reference while its maintained consumer
moves to the public typed API. Broader inventory review and the public raw-reference audit remain
required before the signed rewrite commit.

## Examples commit checkpoint

The examples are committed separately for source review while the production author/compiler
rewrite remains unfinished. They consume the current working-tree `dryv.author` implementation;
this examples-only commit depends on that uncommitted rewrite and is not a standalone release.
The latest proof run passes all 282 tests, positive mypy/Pyright checks, and all 150 marked-invalid
lines in both checkers. The earlier full repository and installed-wheel checks predate the latest
policy-context and field-filter additions; final repository verification remains required.

Review [policy contexts](capability_examples/policycontexts.py) for explicit required/provided
contexts and deferred registration. Providing context does not authorize a caller or satisfy a
rule's required context automatically. Review [field filters](capability_examples/fieldfilters.py)
for selective enum, numeric, temporal, collection and nullability capabilities. The complete
`query.Filter` vocabulary replaces the misleading prototype `StringFilter` name. Direct constants
remain under `query.filter`; standard checkers reject incompatible filter domains, while canonical
validation checks property formats and ordered-enum eligibility. These field capabilities do not
add stored-read predicate operators.

Full inventory acceptance still intentionally fails: 44 implemented, 424 missing and 34 partial
review families. These coarse families are review obligations, not a count of distinct features.
The remaining production work and compiler integration must pass acceptance before the final
rewrite commit.

The [composition matrix](capability_examples/compositionmatrix.py) adds explicit public
application HTTP scope facets, feature-owned declarations and project/application wiring.
Scope facets preserve HTTP settings when resolving storage defaults. The focused scope
regressions cover configuration removal and no-store captures as well as default stores.

The [workflow matrix](capability_examples/workflowmatrix.py) now supplies event roles, scalar/
schema/absent payloads and ports, operation/workflow listeners, role metadata, policy-guarded
transitions and typed nested correlation. `Wait.match(..., within=wait.payload().field(...))`
uses existing canonical paths and rejects another wait's payload. Standard typecheckers reject
incompatible scalar bindings, scalar prefixes and unrelated listener declarations. Approval,
parallel all/first-success joins, compensation and guaranteed array paths keep their existing
focused consumers. The final baseline reconciliation must still account for exported support
contracts and equivalent entrypoints; these are not additional semantic features by themselves.

The [interface matrix](capability_examples/interfacematrix.py) captures all HTTP method/source
families, responses, representations, headers, WebSocket, RPC and interval/daily schedules.
The [interaction matrix](capability_examples/interactionmatrix.py) captures nested present/collect
selections and typed context targets, all surface/view kinds, layouts/flows, invocation,
navigation, theme token kinds, aliases and modes. Public tags/explanations now reach surface,
view, part and theme contracts. Explicit source limitations remain in the ledger: view context
references have no nested source path. App scope contracts also support direct package imports.

At this checkpoint, 435 retained entrypoints still need their final ledger disposition. This
includes DTOs, aliases and convenience methods, not 435 missing semantic features. In particular,
TypeScript operand/rule conveniences need runnable equivalents using existing typed expression
operators, and reference/metadata/type support exports need mapping to their owning examples.
The authoring pass remains open until that reconciliation is complete; subprocess compilation
is still the next separate pass.
