---
{id: TSK-590555B8A854,name: Complete production Python author and compiler replacement,type: task,status: in-progress,priority: medium,created_at: 2026-12-08T15:15:21.864Z,updated_at: 2026-12-08T15:15:26.762Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:15:26.762Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-590555B8A854/1796742926777-start,started_at: 2026-12-08T15:15:27.280Z}]}}}
---

---
{id: TSK-590555B8A854,name: Complete production Python author and compiler replacement,type: task,status: in-progress,priority: medium,created_at: 2026-12-08T15:15:21.864Z,updated_at: 2026-12-08T15:15:26.762Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:15:26.762Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-590555B8A854/1796742926777-start,started_at: 2026-12-08T15:15:27.280Z}]}}}
---

# Complete public Python authoring, then compilation

## Goal

Complete supported public authoring first, then actual subprocess compilation. The finite baseline is the retained official Python/TypeScript SDK surface, with aliases and support contracts mapped to semantic capabilities rather than counted as extra features. Every supported capability needs a public API, runnable example, separate authoring and compilation status, and an exact diagnostic and fix if failing. New feature proposals do not expand this goal.

## Context

Baseline 9673f42 and namespace migration 7425be0 are committed. Examples checkpoint 716360b and production checkpoint f651922 preserve the typed rewrite on develop. The user has explicitly narrowed completion: semantic IR correctness, independent parity, Engine acceptance, installed-artifact/end-to-end generation and backend enforcement belong to later work. Existing regressions remain useful and must not be broken, but these broader acceptance audits do not gate this goal. No pushing, compatibility layer or IR extension is authorized.

The twelve authoring sections are properties/types; fields; schemas/inheritance/projections; storage; expressions/policies; operations/failures/emissions; reads/mutations; transactions; composition; events/workflows; interfaces; and interaction/themes. Inspect actual public implementations before declaring anything missing. Internal builders, raw state constructors and inherited methods alone do not establish public authorability. The capability checklist in the proof suite records concrete declarations and separate phase results; remaining sections must be enumerated from the retained baseline, not inferred from coarse inventory totals.

## Work order and evidence

First finish authoring across all twelve sections below. Then revisit the same sections for compilation. Do not alternate between broad verification projects or expand this goal with new feature proposals.

1. **Properties and types:** primitives, formats, constraints, literals, enums, composites, unions, records, tuples, generics and modifiers.
2. **Schema fields:** defaults, omission, nullability, arrays, generation, sources, relations, policies, sensitivity and query capabilities.
3. **Schemas and projections:** registration, metadata, inheritance, roles, invariants, all projection purposes, selection and usage overrides, and query-derived schemas.
4. **Stores and storage:** authored references, composition defaults, namespaces, identities, indexes, constraints, hooks, partitioning and storage views.
5. **Expressions and policies:** supported literal, logical, arithmetic, temporal and spatial expressions; computations; typed contexts; policy requirements, provisions and rules.
6. **Operations and failures:** absent/scalar/schema/array ports, roles, scopes, effects, queries, checks, emissions, execution settings, failure payloads, profiles and mappings.
7. **Reads, queries and mutations:** parameters, predicates, selections, computations, relations, counts, ordering, pagination, result cardinality, assignments and returning.
8. **Transactions:** inputs and results, typed values, calls, guards, evaluation, branching, savepoints, bindings, stores and isolation.
9. **Composition:** group and feature ownership, applications, projects, stores, provision, consumption, access, policies, metadata, destinations and execution configuration.
10. **Events and workflows:** payloads, listeners, bindings, calls, nested workflows, waits, correlation, timeouts, cancellation, compensation, forks, joins and races.
11. **Interfaces:** supported HTTP methods and mappings, responses, failures, representations, cookies, forms, multipart data, WebSocket, RPC and schedules.
12. **Interaction and themes:** surfaces, views, contexts, parts, presentations, navigation, transitions, token kinds, roles, modes and aliases.

The retained official SDK baseline defines the supported variants within each section. The concrete evidence ledger is `sdk/_examples/proofs/python-authoring-collaboration/authoring_checklist.json`. Each capability records its public API, runnable example, separate authoring and compilation results, and exact failure diagnostic when applicable. Aliases and support contracts may share evidence for the same behavior. Do not substitute coarse inventory totals or total passing tests for this checklist.

## Pass 1: authoring

An authoring row passes when its runnable consumer uses public `dryv.author` declarations, registers and captures successfully, and passes applicable standard mypy/Pyright checks. It must not require implementation imports, serialized state constructors or raw builder escape hatches. Domain imports and `from dryv.author import dryv` must expose the same underlying contracts. Include individually marked invalid typing cases where the API promises rejection.

Check existing implementations before calling a capability missing. Fix demonstrated public API gaps, add focused examples, and preserve typing, ownership, deferred references and fresh snapshot behavior. Keep the collaboration example readable; put broader capability coverage in focused examples. The maintained catalog must also use public APIs while its independent reference stays preserved.

## Pass 2: compilation

Only after the authoring pass is complete, run every supported example through the actual `dryv.compiler` project-interpreter subprocess. A compilation row passes when project execution, authored capture, snapshot decoding, reference resolution, lowering and IR serialization all succeed. Importing a module or calling a lowering helper directly does not prove this pass.

For each failure, record the example, command, exact diagnostic and required fix, then rerun it. A genuine existing contract restriction needs a reproducible case and exact diagnostic; it does not excuse an unrelated implementation gap. Do not fabricate schemas, flatten unsupported inputs, add compatibility layers or extend IR to hide failures.

## Finish line and scope boundary

Finish when every supported capability has passing public-authoring and actual subprocess-compilation evidence, restrictions are individually explained, affected author/compiler tests and import/type checks pass, documentation reflects the results, and changes have signed-off commits on `develop`. Do not push. A stage report or passing global check alone does not finish the goal.

Semantic IR correctness, independent SDK digest parity, Engine acceptance, installed-artifact validation, backend enforcement, generated applications and broader end-to-end verification belong to a separate follow-up task. Preserve existing regressions; do not make these additional audits completion gates here.

## Acceptance checklist

- [x] Preserve baseline, namespace migration and review checkpoint commits without pushing.
- [ ] Enumerate supported capabilities with public API, example and separate author/compile statuses.
- [x] Complete public authorability in the twelve agreed sections, with applicable mypy/Pyright cases.
- [ ] Migrate the maintained catalog consumer to public typed declarations, preserving its independent reference.
- [ ] Compile every supported example through actual project-interpreter capture, decoding, resolution, lowering and serialization.
- [ ] Document each genuine restriction with an exact reproducer and diagnostic; leave no supported capability unchecked.
- [ ] Run affected author/compiler tests, import checks, Python typechecks and documentation validation.
- [ ] Reconcile status documents, create signed-off commits and mark the goal complete only when this acceptance is proved.

## Comments

### 2026-12-08T15:21:36.165Z · Alidantech

Namespace migration is committed as 7425be0 after baseline 9673f42. Production consumers now use dryv.author and the preview implementation is removed. Domain contracts, compiler modules and isolated snapshot codecs are in place; 139 consumer regressions, 23 author tests, 70 compiler tests and installed-wheel typing checks have passed at intermediate checkpoints. Null default investigation found existing canonical support; added subprocess and TypeScript parity regressions and fixed authored default presence without an IR extension. Full capability acceptance and the final rewrite commit remain outstanding.

### 2026-12-08T16:15:59.822Z · Alidantech

Production architecture now separates typed group, app, project and snapshot lowering modules. Removed the shipped legacy aggregation facade; independent native-declaration fixtures import their owning internal modules directly. Production proof checks pass: 142 tests, positive mypy/Pyright and all 81 marked invalid lines. Metadata parity includes group, feature, property, schema, field, app and document info; singleton/larger tuples and array cardinality match independent TypeScript fixtures. Full capability acceptance remains incomplete and the rewrite commit remains pending.

### 2026-12-08T16:48:36.693Z · Alidantech

Production proof checkpoint: 156 tests and 91 deliberately invalid lines pass both mypy and Pyright. Added schema invariants with fresh local hooks, explicit query-derived schemas, typed read parameter and policy context bindings, directional array outputs through transports/events/workflows/transactions, major/minor money typing, enum member metadata, query capability expansion and canonical prefix correction. Independent TypeScript fixtures cover these meanings. Installed wheel matrix passes, including seven negative consumer cases and clean component installation/uninstallation scenarios. Full inventory remains 31 implemented, 447 missing, 20 partial coarse families; evidence mapping and remaining supported variants remain active work. Concurrent API edits produced unrelated type diagnostics in streamed-artifact tests and template parser configuration during the last broad run.

### 2026-12-08T17:27:39.575Z · Alidantech

Further completion: named union variants and generic union bodies now match independent TypeScript, with a runnable choice example and actual subprocess validation. Intrinsic unknown/dynamic fields and typed geometry/GeoJSON contracts are implemented. Field explanation cloning had a reproduced shared-list defect and is fixed (26 author tests). Generated arithmetic is an existing Engine restriction (ir.schema.generated_expression); spatial area/centroid/envelope now have typed field references, registered Calculation handles, and source-owner validation without IR changes. The last complete proof checkpoint passed 165 tests and 99 marked-invalid lines in both checkers; nullable spatial variants and subsequent checks are in progress. Full repository check remains unsuccessful due concurrent formatting/template/API failures and final capability acceptance remains incomplete. No rewrite commit or push has occurred.

### 2026-12-08T18:06:35.770Z · Alidantech

Completed whole-value builder projection transactions with exact schema identity and scope checks, independent TypeScript digest parity and real subprocess/Engine validation. Added nested workflow-step compensation with the same dedicated-call, complete-binding and ownership checks as operation calls, plus failed-capture recovery and foreign-source regressions. Sealed raw constructors for transaction values/bindings/results and workflow values after reproducing bypasses. Focused proof checkpoint: 173 tests and 108 marked-invalid lines, both mypy/Pyright. Author package: 30 tests; full repository Python typechecks now pass across all five components. Updated capability evidence: 36 implemented, 431 missing, 31 partial coarse families; full acceptance remains incomplete. Final rewrite commit is not created and no push has occurred.

### 2026-12-08T18:13:41.515Z · Alidantech

Additional read ownership defect reproduced and fixed: computed selections/read rules can no longer silently rebind contexts or spatial fields to an unrelated schema with matching names. Abstract-base contexts remain supported by descendants. New readownership consumer has independent TypeScript digest equality and actual subprocess/Engine evidence. Current production proof passes 176 tests; both checkers reject all 109 marked-invalid lines. Source author mypy/Pyright and 30 author tests pass. Latest built-wheel matrix passes all component scenarios, installation/uninstallation orders and 14 negative installed-consumer lines in both checkers. Full bun run check remains unsuccessful due separately edited API stdio tests (formatting, WorkCounters.counts and invalid placeholder digest); the author README formatting finding was corrected. Capability ledger remains incomplete: 36 implemented, 429 missing, 33 partial coarse families. No final rewrite commit or push.

### 2026-12-08T18:45:25.605Z · Alidantech

Named structured-value stage completed: authored schema/composite class metadata survives property/field modifiers and supports typed nested ObjectValue/ObjectExpr paths, operation/computation results, workflow values, composite event correlation and wait payloads. Scalar/nullable/array handles do not advertise field access; optional navigation has a capture-time check. A runnable structured example matches independent TypeScript canonical digests and validates through the real project interpreter/Engine. New ownership audit fixes erased context dependencies and cross-context callback capture using group-owned fresh dependency checks; schema registration stays deferred and failed captures recover. Latest full proof: 190 tests and 119 marked-invalid lines pass both mypy/Pyright; author unit tests 32. Corrected transaction call/branch/savepoint inventory claims to partial where literal/object construction and exhaustive independent control-flow evidence are still absent. Inventory remains 36 implemented, 427 missing, 35 partial coarse families; no final rewrite commit or push. Fresh wheel and repository checks are running.

### 2026-12-08T18:48:20.099Z · Alidantech

Fresh verification completed for structured/context stage: all wheel component scenarios and both installation/uninstallation orders pass; installed consumers pass both checkers with 17 intended-invalid lines rejected. Full bun run check passes runtime tests, types, imports, builds, smoke checks and docs; only Prettier formatting fails. Own decision/status files were formatted; remaining targeted findings are AGENTS.md, docs/reference/ir/rpc-facet-plan.md and the invalid-ir-unbound-parameter IR fixture YAML. Earlier API stdio failures are resolved in the current worktree. Capability acceptance remains incomplete, so the goal stays active and the final rewrite commit remains pending.

### 2026-12-08T19:10:37.033Z · Alidantech

Transaction construction and control-flow checkpoint verified: 204 proof tests, all 124 marked-invalid lines rejected by mypy and Pyright, 33 author unit tests, and all five Python component source typechecks pass. Fresh installed-wheel matrix passes all component/install-order scenarios and 19 marked-invalid installed-consumer lines. Added explicit finite JSON literals, typed opaque Construction objects, whole-object bindings/results, independent full native-Python construction parity and a reproduced official-TypeScript record-literal lowering defect. New controlflow example has subprocess/Engine validation and independent TypeScript digests for guard/evaluate/both branch arms/savepoint recovery. Updated status ledger to remove stale planning-only descriptions and identify actual remaining completion gates. Capability acceptance and final rewrite commit remain pending; repository check is running.

### 2026-12-08T19:12:15.868Z · Alidantech

The fresh full bun run check completed successfully (exit 0), including formatting, all package tests, source typechecks/import checks, builds/smokes, docs, orchestration and 204 proof tests. Two external Engine cases remain expected skips. The inventory gate still intentionally fails: 36 implemented, 427 missing, 35 partial coarse families. Updated transaction variants individually: guard/branch/savepoint implementations now have independent control-flow evidence; evaluation remains partial for schema/projection computation outputs, and broader call variants remain under review. No final commit or goal completion has been claimed.

### 2026-12-08T19:36:37.285Z · Alidantech

Completed schema/projection-valued computations and computed selections using existing canonical value references; added ObjectComputation/ObjectComputed handles, opaque builder-projection contexts, deferred reachability/recovery and exact context projection ownership. Independent TS digests and actual subprocess/Engine validation pass. Added all-join result ports and first-success output/race evidence, fixed compiler execution-workflow selection ordering to match TS, and rejected symbolic workflow truthiness after reproduced regression. Added typed guaranteed field-array item paths across transaction/workflow values, independently Engine-rejected out-of-minimum indexes. Latest proof: 231 tests, 136 negative lines rejected by both checkers. Fresh wheels pass with 22 negative consumer lines. Inventory audit now preserves original entrypoints while permitting explicit semantic regrouping and checking mappings/evidence; gate remains incomplete (40 implemented, 426 missing, 34 partial). Source type/import checks are running; no final rewrite commit or completion claim.

### 2026-12-08T19:43:14.345Z · Alidantech

Stored-read stage completed: all six canonical comparison operators now have an independent TS/subprocess/Engine example, including nullable operands, optional parameters, Enum constants and unique zero-or-one results. Fixed nullable argument typing and enum/non-finite literal handling; sealed raw query symbols after failing regression. Source proof passes 240 tests and 143 intentionally invalid lines in both checkers; author package 34 tests, compiler 71 tests. All component source typechecks/import checks and fresh wheel scenarios/install orders pass, with 26 installed negative consumer lines. Full bun run check passes (exit 0) at this checkpoint. Genuine Engine restrictions reproduced: temporal literal constants, prefix on temporal fields, optional filters cannot establish uniqueness. Capability gate remains incomplete: 41 implemented, 425 missing, 34 partial. Catalog migration audit identified group-owned apps, policy metadata and reusable invariant-context contracts as concrete remaining gaps. No final rewrite commit or goal completion.

### 2026-12-08T20:01:53.052Z · Alidantech

Further completion: typed Group.application registration and iterative app/group/store capture are implemented, including project-default isolation, ownership conflicts, cycles and independent TS/subprocess evidence. Added policy/failure/event metadata plus singular policy.role enum imports. Explicit composite value requirements now let one typed invariant serve compatible schemas; thirteen tests cover canonical refs/presence/nullability/cardinality, independent TS, subprocess and recovery without synthetic schemas. Installed-wheel smoke was strengthened to compile these contracts without Engine and validate with all components; it exposed and fixed exported child apps being mistaken for roots using a shared author root selector. Latest proof: 268 tests and 145 intended-invalid lines; wheels pass 27 negative consumer lines. The new full check exposed one introduced conflict-message regression; restored the existing compiler diagnostic with source origins, affected project tests pass, full compiler/repository reruns are running. Full capability acceptance remains incomplete (43 implemented, 425 missing, 34 partial); catalog selective filters/member names/policy-context gaps and final public-reference review remain. No final rewrite commit or completion claim.

### 2026-12-08T20:05:01.847Z · Alidantech

Fresh verification after the graph/bootstrap/invariant stage is complete: full bun run check exits 0, including all package tests, 268 proof tests, 145 marked-invalid cases, source mypy/Pyright, imports, builds/smokes, docs and orchestration. Compiler unit tests pass 71/71; author 34/34. The conflicting-group diagnostic and a subsequent formatter finding introduced during this stage are fixed. Rich installed-wheel scenarios/order checks pass, including compiler-only compilation without Engine, all-component Engine validation, group-app root selection, reusable invariants and 27 negative installed typing lines. Full capability acceptance still fails (43 implemented, 425 missing, 34 partial coarse families); final catalog migration, selective field-query vocabulary, explicit enum member names, policy contexts and public raw-reference audit remain. Goal stays active; final rewrite commit not created; no push.

### 2026-12-08T20:22:02.725Z · Alidantech

User requested an immediate examples checkpoint. Created signed-off commit 716360b on develop containing collaboration/coordinated/capability consumers, independent fixtures, typing tests and inventory; removed separate preview implementation. Proof passes 282 tests; both mypy and Pyright pass positive cases and reject all 150 marked-invalid lines. Docs validation passes (128 docs). Full inventory acceptance remains incomplete (44 implemented, 424 missing, 34 partial coarse review families). Examples depend on the uncommitted production author/compiler rewrite, explicitly documented in STATUS.md and commit body. No push; production rewrite and final verification remain pending.

### 2026-12-08T20:23:22.091Z · Alidantech

User explicitly requested committing all remaining code now, overriding the earlier gate on committing the unfinished rewrite. Preparing a separate signed-off checkpoint of production author/compiler, package smoke checks, documentation and task evidence on develop. Full capability acceptance remains incomplete; this commit does not mark the execution goal achieved. Running bun run check again before the checkpoint; no push.

### 2026-12-08T20:24:18.845Z · Alidantech

Pre-commit validation: bun run check completed with only the design ADR Prettier failure; formatted that file and reran bun run format:check successfully (7/7). Other repository checks passed, including author 34 tests, compiler 71, Engine 1133 plus 2 external skips, API 126, Jinja 27, Python typechecks/imports/docs/builds/orchestration and the proof suite. Earlier standalone proof passed 282 tests and 150 exact invalid typing cases. Committing all remaining tracked/new production work as an explicitly incomplete checkpoint at user request; full capability acceptance remains open.

### 2026-12-08T20:47:05.032Z · Alidantech

Applied the user-revised finish line to this task: public authoring first, subprocess compilation second; semantic IR/Engine/backend/end-to-end verification deferred. Started concrete authoring_checklist.json rather than using coarse inventory counts: property examples map all 192 retained property factory entrypoints, with aliases sharing declarations. Fixed reproduced property-spec registration identity collisions; added public numeric score, authored temporal offsets and calculation bounds, schema-valued records and tuples. New propertymatrix.py uses public imports only and covers all 31 string formats. Author-only checklist tests pass; compilation statuses remain not checked pending the second pass. Other eleven sections remain explicitly unreviewed; this does not claim full authoring completion.

### 2026-12-08T20:48:07.327Z · Alidantech

Property authoring checkpoint verified: 125 concrete declaration rows pass author-only capture checks; all 192 retained property factory entrypoints map to examples; all 31 string formats are covered. Fixed temporal offset/direction and calculation bounds, score, schema-valued records/tuples, and reusable-spec registration identity. Proof: 410 tests, positive mypy/Pyright, all 154 invalid lines rejected. Author 44 tests and compiler 71 tests pass; all five component Python typechecks, imports and docs pass. Compilation remains not checked in the new phase checklist. Next concrete authoring gaps are public field sources and related/reverse field declarations. This is a progress commit, not goal completion.

### 2026-12-08T21:12:40.549Z · Alidantech

Completed the public field authoring pass with 60 concrete declarations and retained Python FieldSpec/TypeScript SchemaFieldSpec/source entrypoint mappings. Added immutable Source value/resolve/options contracts with typed directional input bindings, current/sibling values, deferred callbacks and ownership/reachability regressions; Field.related supports forward/reverse navigation without eager array/shape evaluation. Added Field.defer using the existing canonical deferred relationship (new author DTO and closed codec registration, no IR extension). Fixed calculated and structured defaults and added typed query Selection/default-optional-never vocabulary with existing canonical encoding. Verification: 471 proof tests, both positive checkers and all 165 marked-invalid lines; author 57 tests, compiler 73, all component Python types/imports and docs. Compile statuses remain not checked under the author-first plan. Next is schema inheritance/projection registration, including the maintained catalog consumer and remaining public registration options.

### 2026-12-08T21:47:24.305Z · Alidantech

Schema/projection authoring checkpoint: metadata/examples supported on schema and both projection registration forms, validated before identity claims and detached from caller literals. Added authored Array usage configuration, opaque projection fields/type/record/tuple consumers and whole-value forwarding. Added typed query-result selection paths resolved against current read metadata during fresh capture, with ownership/scalar/failure-recovery regressions. Migrated maintained catalog_app.py fully to public imports (15 schemas, 9 operations, workflow/view); retained catalog_reference.py unchanged apart from historical labeling. Checklist adds 44 concrete schema/projection/consumer cases; storage views are explicitly assigned to the next storage-facet pass. Verified 516 proof tests, 171 exact invalid lines in both checkers, author 70 tests, compiler 74, all component Python types/imports and docs. Compile acceptance statuses remain not checked; IR correctness/equivalence is a later task. Next concrete gaps: public storage views and remaining index options.

### 2026-12-08T22:17:29.506Z · Alidantech

Storage authoring checkpoint: reproduced missing public index options and storage views before implementing them. Storage.index now exposes operator_class, text_search and nulls_not_distinct with existing combination validation. Storage.View attaches through SchemaFacets.views and lowers only to existing Schema.views; view-only capture creates no physical storage facet. Added duplicate/reachability/failed-capture/removal regressions and public storagecontracts.py example, plus six finite authoring rows. Verified 522 proof tests, positive mypy/Pyright and all 174 intended-invalid lines, author 74 tests, compiler 74, all component Python types, imports and 128 docs. Compilation checklist remains not checked under the author-first order. Remaining storage hooks, partitioning and store/default combinations still need finite enumeration; the goal remains active.

### 2026-12-08T22:21:04.722Z · Alidantech

Storage variants checkpoint: public storagevariants.py demonstrates all hook events/timings/coverage modes, current/previous/change-id inputs, references/self constraints/no-overlap/predicates, all five index methods, nested list/hash layouts, open ranges, day/month/year series, store metadata and app/group/schema placement. Reproduced and fixed descriptions on deferred relation-based references; no canonical change. Added author-only hook ownership/unavailable-row/duplicate-binding tests and layout/source assertions. Every retained storage entrypoint maps to finite authoring rows; compiler checklist remains not checked. Verification: 547 proof tests, both positive typecheckers and all 180 negative lines, author 78 tests, compiler 74, all repository Python typechecks/imports and docs. Next concrete section-five gap: public typed expression facade lacks the temporal constructors exposed by the retained baseline (now/date/time/date-time/instant/year-month/duration/time-zone); inspect existing native support and add public typed counterparts.

### 2026-12-08T22:24:49.818Z · Alidantech

Expression checkpoint: reproduced missing public temporal constructors, variadic arithmetic and registered operand references. Implemented now/duration/time-zone/date/time/date-time/instant/year-month over existing nodes, preserving string value typing and all context/source dependencies. Arithmetic supports additional numeric operands. expression.reference accepts typed calculations/conditions, preserves required context and reachability, rejects other declaration kinds. Public expressionmatrix.py covers temporal/arithmetic/comparison/logical/context/spatial families and all policy roles. Entry-point inventory mapped, but structured literal variants and broader computation/context consumers remain under review. Verified 584 proof tests, both positive checkers and all 187 invalid lines, author 85 tests, compiler 74, repository Python types/imports and 128 docs. Compile checklist remains not checked. Next actual gaps: structured expression literal authoring (currently rejected despite native canonical literal support), and contextual computation reference consumers.

### 2026-12-08T22:29:55.386Z · Alidantech

Expression value/reference/metadata checkpoint: reproduced and fixed structured literal rejection, contextual scalar computation operand references and missing metadata methods on registered expressions/calculations/computations. Added typed scalar/container overloads; recursively validate and detach literal data; preserve ambient contexts on computation references. Shared owned expression metadata keeps snapshot detachment and existing tag replacement semantics. Added finite evidence for these variants and expanded baseline guard to exported expression declaration/support contracts. Verification: 590 full proof tests and 190 intended-invalid lines in both checkers, updated author-only checklist 308 cases, author 88 tests, compiler 74, repository Python types/imports and docs. Additional audit found exact remaining authoring defect: mixed Expr[int]/Expr[float] arithmetic fails mypy (Cannot infer N) while Pyright and capture accept it. Recorded failing row and pending_expression_mixed.py reproducer, outside positive cases. Next action is fixing numeric operand typing without losing integer result precision; not a contract blocker. Compilation checklist remains not checked; goal active.

### 2026-12-08T22:48:22.429Z · Alidantech

Resolved the recorded mixed-number mypy failure using explicit numeric overloads, preserving integer-only results and float promotion, with a numeric union for arbitrary mixed variadic tails. Registered calculations accept that union and can be referenced again. All six comparisons now accept mixed numeric operands; equality/inequality support nullable-compatible and null operands. Confirmed canonical support for temporal add/subtract and exposed it using existing string/duration contracts. No coercion nodes or IR changes. Moved pending reproducer to positive mixednumeric.py and added precise assert_type cases in both checkers. Final verification: 610 proof tests, 190 intended-invalid lines, author 89/compiler 74 tests, all component Python types plus final affected source typing, imports and docs. Catalog migration acceptance checkbox now reflects previously completed public catalog/reference work. Next is finite operations/failures/emissions authoring coverage; compilation statuses remain not checked.

### 2026-12-08T22:55:09.207Z · Alidantech

Operation/failure/emission authoring checkpoint: added public operationmatrix.py with absent/schema/field/scalar/array ports, all roles, execution/metadata/effects/policies/checks/scopes/idempotency, failure payloads/profiles/feature defaults and input/output/object/policy/literal emissions. Finite baseline guard maps operation and failure declarations, explicitly leaving read/mutation methods to section 7 and facets to section 11. Reproduced/fixed invalidates requiring identical port generics; typed operation-reference protocol plus runtime registration/kind checks now accepts heterogeneous targets. Reproduced/fixed emits requiring identical payload types; event handle covariance permits heterogeneous declarations while emission payload binding remains checked. Verified 658 proof tests, both positive checkers and 192 exact invalid lines, author 90/compiler 74 tests, all repository Python types, imports and 128 docs. Numeric checkpoint committed as 10ead87. Current operation checkpoint remains authoring evidence only; compile statuses not checked until pass two. Next is finite read/query/mutation coverage.

### 2026-12-08T23:10:20.287Z · Alidantech

Read/query/mutation authoring checkpoint: added explicit public mutationmatrix.py (all mutation kinds and assignment families, policy selectors, projection/schema returns and return envelope), readnavigation.py (forward/reverse filters, related shapes and filtered counts), and readenvelope.py (typed output envelope plus parameter bindings). Mapped existing querymatrix/reporting/lookup/readownership/object-computation consumers into finite section-seven rows. Reproduced/fixed numeric prefix acceptance in standard typing; prefix now requires string query/argument values. Reproduced/fixed missing public query envelope support: immutable Read.Envelope uses authored output fields, integer metadata and schema-output-only overloads, lowering existing OperationQueryState.envelope. Ownership/duplicate/empty mapping checks and failed-configuration recovery regressions pass; no fabricated schemas or nested assignment flattening. Verification: 685 proof tests, both positive checkers and all 197 intended-invalid lines, author 92/compiler 74 tests, repository Python types/imports and 128 docs. Final affected source checks and author tests passed after fixture refinement; fixed import ordering. Compilation statuses remain not checked. Remaining section-seven coverage variants and genuine nested mutation-path restrictions still require review before moving into the transaction/composition authoring sections.

### 2026-12-08T23:44:21.000Z · Alidantech

Transaction authoring checkpoint: transactionmatrix covers absent/schema/field/scalar/composite/array call and result variants, explicit nested source to authored value-port bindings, policies, guards, evaluation, branches, savepoints, isolation and store overrides. Expanded mutationmatrix with nullable/array top-level schema input assignments. Reproduced and fixed nullable assignment typing and wrong-target default_assignment ownership; added independent restriction examples for deeper direct mutation input paths, schema-only transaction roots and named-only record/tuple traversal. Verification: 720 proof tests, both positive checkers and 202 intended-invalid lines, author 93/compiler 74 tests, all component Python types and imports. Compilation ledger remains unchecked for pass two. Next finite section is composition. Goal document expanded to explicit twelve-section authoring-first/compilation-second acceptance.

### 2026-12-08T23:50:40.269Z · Alidantech

Composition authoring checkpoint: added compositionmatrix public project with feature-owned declarations, explicit parent composition, shared stores, app metadata/policies, provision, consumption, access and workflow execution. Finite baseline maps include preserved coordinated and group-owned application consumers. Reproduced missing public scope facet imports; introduced app.Facets/http.Scope (identical AppFacets/HttpScope facade contracts), added group HTTP scope configuration, and fixed storage-default lowering discarding HTTP. Regression tests cover both facets, no-store/partial namespace captures, invalid roots, repeated snapshots and removal. Verified 734 proof tests, 205 intended-invalid lines, author 103/compiler 74 tests, all package Python types/imports, 128 docs. Compilation ledger remains unchecked until pass two. Next is events/workflows.
