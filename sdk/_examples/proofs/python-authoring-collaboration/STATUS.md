# Python authoring preview: failures and remaining work

Reviewed on **2026-12-08**, on `develop`. This is the migration-readiness ledger for the
review prototype. The production Python authoring API has **not** been replaced, and
full capability acceptance has **not** been reached. This document records prerequisites
for a later migration plan; it does not authorize or begin that migration.

## Verification baseline

| Check                      | Last verified result                                                                           | What it establishes                                                                                   |
| -------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Prototype `check.py`       | Passed: 138 tests; positive mypy and Pyright checks; both rejected all 80 marked-invalid lines | Covered examples, ownership regressions, typing, subprocess capture and selected semantic comparisons |
| Repository `bun run check` | Passed in the preceding implementation run; 37 existing TypeScript lint warnings               | Repository checks passed for that implementation; warnings remain                                     |
| Full inventory acceptance  | **Fails**, rechecked for this ledger                                                           | 30 implemented, 452 missing and 16 partial review families; 468 require review or implementation      |

Passing regression checks do not establish complete official-SDK parity. Deliberately
invalid examples are expected rejections, not unexpected test failures. The previous full
check was not rerun merely to write this document; documentation validation is separate.

Reproduce from the repository root:

```bash
uv run --project source/plugins/authoring/python/compiler python sdk/_examples/proofs/python-authoring-collaboration/check.py
uv run --project source/plugins/authoring/python/compiler python sdk/_examples/proofs/python-authoring-collaboration/capability_inventory.py --require-complete
bun run check
```

The second command currently exits with status 1:

```text
30 implemented, 452 missing, 16 partial
Full acceptance is incomplete: 468 capability families need review or implementation.
```

The [entrypoint inventory](capabilities.json) and [semantic catalog](semantic_capabilities.json)
cover 1,650 exported surfaces grouped into 498 review families. These are **not 498 distinct
features**, and these counts are not a completion percentage. Aliases and support contracts
can share behavior; some implemented behavior still lacks a reviewed inventory mapping.
Many catalog descriptions remain generic and need capability-specific refinement. No family
is currently classified `contract-blocked`; the specific limitations below must not become
an excuse to relabel unrelated missing work as blocked.

## Known rejected or unsupported declarations

| Case                                                               | Current behavior and consequence                                                                                                                                                                            | Required follow-up / owner                                                                                                                                                                           |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Explicit `Field(Text).nullable().default(None)`                    | Rejected: `An explicit null default cannot be preserved by the current authored-state codec`. Official `FieldSpec` tracks default presence, but `SchemaFieldState` loses it. Ordinary nullable fields work. | Author/Compiler: trace omitted, null and literal defaults through capture, encoding, Engine and pack consumption. Determine whether existing `v1alpha1` suffices before proposing a semantic change. |
| `Field(Text).nullable().array()`                                   | Rejected to avoid advertising nullable elements when field nullability applies to the whole array. Use `.array().nullable()` for a nullable array; nested `Type` expressions describe nullable elements.    | Author: settle modifier typing and projection of an already-nullable source into an array. Static rejection is not equally precise in both checkers.                                                 |
| Builder-created `ProjectionSchema` in transaction bindings/results | Rejected with `Transaction bindings currently require class projections` or `Transaction results currently require class projections`. Class projections work.                                              | Author: finish typed transaction plumbing without manufacturing schema attributes or changing canonical semantics.                                                                                   |
| Nested direct mutation input assignments                           | Existing direct assignment references lack field paths. Top-level fields and whole-schema references are supported; transaction values have a different path contract.                                      | Author/Compiler: reproduce each unsupported mapping and document an explicit proposal. Do not flatten inputs or silently introduce IR members.                                                       |
| Nested workflow compensation and deep composite-value paths        | Complete adapters and regression evidence are absent. Nested workflows and deep schema paths have examples; this does not establish these other variants.                                                   | Author: implement against existing workflow contracts, then test ownership and independent parity.                                                                                                   |
| Cross-schema storage `same`                                        | Preview rejects this use; use a field relation plus storage `references(..., match=...)`. The current Engine `same-as` validation must not be treated as proof of cross-schema enforcement.                 | Author/Engine: retain the distinction between application relations and storage constraints; investigate broader validation separately.                                                              |
| Task dependency DAG / self-edge prevention                         | The example does not establish either guarantee. An acyclic task-parent tree is a different constraint.                                                                                                     | Engine: a separately reviewed semantic proposal is needed for unsupported graph guarantees.                                                                                                          |
| Multi-field `Output` marker                                        | Removed from prototype public imports because it had no usable supported contract. Use an explicit schema/property output or no output.                                                                     | Author: review any future structured port contract separately; production consumers have not been migrated or removed.                                                                               |

Composite values also deliberately reject schema-only facets, relationships, defaults,
mutation modes, field policies/query configuration and projected members rather than losing
them during lowering. This is a capability boundary, not permission to silently discard meaning.

Representative reproductions live in [completion tests](tests/test_completion.py),
[valid typing cases](tests/typing_valid.py), [invalid typing cases](tests/typing_invalid.py),
and the existing capability tests. In particular, the completion
tests cover explicit null-default information loss, composite rejection, scalar transaction
results, deep schema paths, compensation reuse and typed storage hooks.

## Remaining implementation and evidence

“Available” below means working examples or selected regressions exist. It does not mean
every official variant or public symbol has been accepted.

| Domain                          | Available evidence                                                                                                                                        | Still required before claiming complete coverage                                                                                                                                                                                                                                             |
| ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Types and properties            | [Advanced values](capability_examples/advanced.py); selected official Python digests; generic arity/free-parameter checks                                 | All numeric/temporal format and constraint variants; complete union/discriminant evidence; broader typed tuple/union arities; generic composition and nested modifier cases. Dynamic structures must not promise inferred attributes. Temporal values currently remain strings.              |
| Fields, schemas, projections    | Class inheritance, local hooks, ownership, explicit projection purposes, class and selection-builder forms                                                | Complete generation/source/reverse-field families, geometry/dynamic/unknown variants, invariants, query-derived schemas and storage views; all projection eligibility/policy/usage combinations and nullable-source collection typing.                                                       |
| Storage                         | Store defaults, identity, references, partitioning examples and typed change-source hooks                                                                 | Exhaustive index predicates/options, partition variants, hook timing/coverage/bindings, descriptions and backend planning/enforcement evidence. A valid canonical declaration is not proof that a backend enforces it.                                                                       |
| Expressions and policies        | Typed contexts, boolean rules, distinct computations and transaction evaluation                                                                           | Full temporal/spatial/arithmetic families, computation value combinations, required/provided policy contexts and all rule-binding ownership cases.                                                                                                                                           |
| Operations, failures, mutations | Absent ports, directional bindings, explicit effects, failure payloads/defaults, selected mutations and scalar transaction calls                          | Complete execution settings, failure profiles/database mappings, array outputs, operation-query/envelope bindings and mutation variants; projection-handle transaction support and exhaustive branch/savepoint/evaluation evidence.                                                          |
| Reads and queries               | [Reporting](capability_examples/reporting.py); typed parameters, filters, ordering, both pagination styles, counts, computed and related selections       | Complete operator/type matrix, operation parameter/policy bindings, optionality/completeness checks across variants, deep/composite shapes and forward/reverse computed selections. Field-query `CONTAINS` does not imply stored-read predicates support it.                                 |
| Composition                     | Coordinated project parity, store resolution, feature-owned declarations and failure defaults                                                             | Every feature-owned variant, metadata, execution/destinations, consumption/provision/policy combinations; all cross-app/reachability and failed-capture cases.                                                                                                                               |
| Workflows                       | [Approval](capability_examples/approval.py); basic independent SDK digests; waits, correlation, timeout, nested calls, compensation and parallel branches | Nested compensation, deep composite paths, complete first-success/race/join output aggregation, cancellation/failure variants and metadata; full forward-reference and application-isolation evidence.                                                                                       |
| Interfaces                      | Explicit HTTP mappings and selected non-JSON, WebSocket, RPC and schedule examples                                                                        | Exhaustive headers/cookies/form/multipart/representation/failure mappings, metadata and execution configuration. Each must preserve operation contracts and grant no implementation or access.                                                                                               |
| Interaction and themes          | [Interaction](capability_examples/interaction.py); list/detail/edit flow; theme parity; alias ownership/cycles and long-chain author lowering             | Complete part/view/context ownership, nested selectors, forward presentation references, all metadata/role/mode/token variants and app attachment. Long author-side alias chains do not establish Engine/backend depth support. Singular enum namespaces remain incomplete in these domains. |

Across all domains, finish the reference-taking/public-symbol audit, including constructor
escape hatches and configuration choices. Read-only state or inherited SDK methods are not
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
- Both import choices: small domain imports and the complete `from authoring_preview import dryv`
  facade must use identical contracts and canonical lowering.
- Explicit defaults and ownership: storage selection must not introduce persistence, access,
  authorization, effects, participation or stronger isolation. Compare effective store placement
  when intentional group-facet structure changes prevent whole-IR digest equality.

## Before planning production integration

1. Refine the catalog into reviewed semantic capabilities. Attach variant-specific evidence,
   close supported missing/partial items, and give genuine blockers a reproducible diagnostic
   and separate improvement proposal. Reconcile the acceptance command with those reviews.
2. Review the complete examples and decide the unresolved API contracts above. Record intentional
   API removals and changed defaults explicitly, rather than preserving an accidental second API.
3. Design the production package split and import surface. Preserve the simple facade and domain
   imports as two choices over the same contracts; validate installed-package typing markers,
   Python 3.11 behavior and dependency-free SDK artifacts.
4. Audit the adapter's dependence on official SDK internals and subclasses. Plan authored-state,
   compiler imports and subprocess encoding/decoding together, preserving origins, identities,
   reachability, deterministic output and snapshot isolation.
5. Inventory repository callers, fixtures and documentation that must move together. Establish
   canonical digest/effective-meaning baselines and Engine diagnostics before changing them.
6. Resolve the null-default investigation and other proposals independently. Do not extend IR or
   promise unsupported guarantees as an incidental part of moving code.
7. Define production acceptance with author/compiler/Engine tests, installed consumer mypy and
   Pyright checks, import checks, docs checks and `bun run check`.

Some narrow supporting production changes already exist: authored input references preserve an
optional top-level field, the compiler handles whole-schema/top-level-field references, and Engine
inheritance validation has a 64-level guard. They do not constitute integration of the prototype.
Policies, handlers, persistence execution, workflow execution and UI rendering remain downstream
responsibilities. No production replacement, commit, push or publication is part of this ledger.
