---
{id: TSK-590555B8A854,name: Complete production Python author and compiler replacement,type: task,status: in-progress,priority: medium,created_at: 2026-12-08T15:15:21.864Z,updated_at: 2026-12-08T15:15:26.762Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:15:26.762Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-590555B8A854/1796742926777-start,started_at: 2026-12-08T15:15:27.280Z}]}}}
---

# Replace Python authoring after the shared namespace migration

## Goal

Finish the user-approved Python author and compiler replacement using the reviewed schema classes, typed handles, concise imports and predictable defaults. The public packages must support both domain imports and the complete dryv facade without a compatibility surface for the old batch builder API. Canonical Runtime IR remains the only semantic authority.

## Context

The execution goal is already active. Signed baseline commit 9673f42 preserved the review proof; signed namespace commit 7425be0 moved Engine, API, author, compiler and Jinja under the native dryv namespace. The rewrite is now uncommitted work on develop. Existing task workspace and managed AGENTS additions arrived during implementation and are unrelated changes to preserve. The original inventory records 1,650 exported surfaces; a frozen manifest protects its obligations from disappearing when the old public API is removed. Passing tests alone do not close its missing and partial capabilities.

## Acceptance checklist

- [x] Preserve the tested baseline and signed namespace commit without pushing.
- [ ] Complete typed production contracts, public domains, composition and snapshot lifecycle behavior.
- [ ] Remove the separate review implementation and migrate maintained consumers and fixtures.
- [ ] Complete supported capability coverage with evidence and precise documented contract blockers.
- [ ] Verify positive and deliberately invalid source consumers with both mypy and Pyright, including installed wheels.
- [ ] Verify subprocess compilation, Engine validation, ownership and independent semantic parity.
- [ ] Run affected package checks, import checks, documentation checks and bun run check.
- [ ] Create the signed rewrite commit, report evidence and complete the execution goal only after acceptance.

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
