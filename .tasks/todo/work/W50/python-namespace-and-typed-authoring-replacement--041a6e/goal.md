---
{id: GOAL-GRP-E46B20041A6E,name: Python namespace and typed authoring replacement goal,type: documentation,extra: {created_at: 2026-12-08T15:15:17.792Z,group: GRP-E46B20041A6E}}
---

# Complete Python authoring, then compilation

## Goal

Complete the supported public Python authoring API and compiler on `develop`. A consumer must be able to author every supported capability from the retained official Python/TypeScript baseline using `dryv.author`, then compile its example through the actual `dryv.compiler` project-interpreter subprocess.

The finish line is a finite feature checklist with authoring and compilation results for every supported capability. Do not expand this goal with new feature ideas or another general architecture review.

## Scope and evidence

Use `sdk/_examples/proofs/python-authoring-collaboration/authoring_checklist.json` as the capability ledger and TSK-590555B8A854 as the implementation task. Preserve the retained official baseline and independent fixtures. Inspect the existing public implementation before declaring a capability missing. Aliases, overloads and support contracts may share one semantic capability.

Each capability must record its supported behavior, public API, runnable example path and declaration, separate authoring and compilation statuses (`passing`, `failing`, or `not checked`), and the exact reproducer, diagnostic and required fix for any failure. An export or a passing overall test count alone does not establish capability support.

## Pass 1: complete authoring in this order

1. **Properties and types:** primitives, formats, constraints, literals, enums, composites, unions, records, tuples, generics and modifiers.
2. **Fields:** defaults, omission, nullability, arrays, generation, sources, relations, policies, sensitivity and query capabilities.
3. **Schemas and projections:** registration, metadata, inheritance, roles, invariants, projection purposes, selection, renaming, usage overrides and query-derived schemas.
4. **Stores and storage:** authored references, defaults, namespaces, identities, indexes, constraints, hooks, partitioning and views.
5. **Expressions and policies:** literals, logic, comparisons, arithmetic, temporal/spatial expressions, computations, contexts and policy rules.
6. **Operations and failures:** absent/scalar/schema/array ports, roles, scopes, explicit effects, queries, checks, emissions, execution settings, payloads, profiles and failure mappings.
7. **Reads, queries and mutations:** parameters, predicates, selections, computations, relationships, counts, ordering, pagination, result cardinality, assignments and returning.
8. **Transactions:** inputs/results, typed values, calls, guards, evaluation, branches, savepoints, bindings, stores and isolation.
9. **Composition:** groups, features, applications, projects, store composition, ownership, provision, consumption, access, policies, metadata, destinations and execution.
10. **Events and workflows:** payloads, listeners, bindings, calls, nested workflows, waits, correlation, timeouts, cancellation, compensation, forks, joins and races.
11. **Interfaces:** HTTP methods, input/output mappings, responses, failures, representations, headers, cookies, forms, multipart data, WebSocket, RPC and schedules.
12. **Interaction and themes:** surfaces, views, contexts, parts, presentations, navigation, transitions, token kinds, roles, modes and aliases.

For each section, enumerate supported variants from the retained baseline, demonstrate existing support, fix actual gaps and record evidence before moving on. Authoring passes when the consumer uses public typed declarations, registers and captures successfully, and passes applicable standard mypy/Pyright checks. Include marked-invalid consumer cases for advertised typing guarantees.

Do not require implementation imports, serialized-state construction or raw builder escape hatches. Keep domain imports and `from dryv.author import dryv` backed by the same contracts. Keep collaboration readable and use focused capability examples for broader coverage.

## Pass 2: compile the same checklist

After finishing the authoring pass across all twelve sections, revisit the same sections and examples in the same order. For each example, verify actual project-interpreter subprocess execution, authored capture, snapshot decoding, reference resolution, compiler lowering and successful IR serialization. Importing an example or calling a lowering helper directly does not establish compilation success.

Record the exact failing stage and diagnostic, fix the implementation and rerun the affected example. Do not mark compilation passing based only on authoring success. Preserve deterministic output, ownership, reachability, deferred references and fresh snapshot isolation.

## Existing restrictions

A genuine existing contract restriction needs a runnable reproducer, exact diagnostic, affected capability and explanation of the boundary. Do not label an implementation gap blocked merely because it is unfinished. Do not hide restrictions using fabricated schemas, automatic input flattening, compatibility layers or IR extensions. Keep any semantic improvement proposal separate from this goal.

## Completion criteria

The goal is complete only when every supported capability has a public authoring example and both authoring and actual subprocess compilation pass. No supported capability may remain failing or unchecked. Every genuine restriction must be individually explained with reproducible evidence, and the ledger must reflect actual results.

Run affected author/compiler tests, applicable mypy/Pyright checks, import checks and documentation checks. Preserve existing regressions. Document the changes and create signed-off commits on `develop`; do not push. The final report must identify the examples, results, commits and genuine restrictions rather than generic remaining-work categories.

## Separate follow-up

Validating generated IR semantics, independent SDK parity, Engine acceptance, installed artifacts, backend enforcement, generated applications and broader end-to-end verification are later work. They are not additional completion gates for this goal. Preserve the completed baseline and namespace migration rather than restarting them.
