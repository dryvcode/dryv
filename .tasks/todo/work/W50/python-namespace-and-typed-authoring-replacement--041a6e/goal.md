---
{id: GOAL-GRP-E46B20041A6E,name: Python namespace and typed authoring replacement goal,type: documentation,extra: {created_at: 2026-12-08T15:15:17.792Z,group: GRP-E46B20041A6E}}
---

# Complete Python authoring, then compilation

## Goal

Complete the public Python authoring API and compiler on `develop`. Every supported semantic capability in the retained official Python/TypeScript baseline must be expressible through public `dryv.author` APIs and have a runnable example that compiles through the actual `dryv.compiler` project-interpreter subprocess.

## Execution order

Finish authoring first, in this order: properties/types; fields; schemas/inheritance/projections; stores/storage/constraints; expressions/computations/policies; operations/failures/emissions; reads/queries/mutations; transactions; composition; events/workflows; interfaces; interaction/themes. Then check compilation against the same capability checklist in the same order. Existing public implementation must be checked before labeling a capability missing.

For each capability, record its public API, example path, separate authoring and compilation status, and exact reproducer/diagnostic/required fix for failures. Use the retained official baseline; aliases, overloads and exported support contracts do not become extra features. New feature proposals do not expand this goal. The detailed task is TSK-590555B8A854; its capability evidence lives in `sdk/_examples/proofs/python-authoring-collaboration/authoring_checklist.json`.

## Completion

Authoring passes through runnable public typed declarations and applicable mypy/Pyright checks, without implementation imports or raw state construction. Compilation passes through project execution, capture, decoding, resolution, lowering and successful IR serialization. Every supported capability needs both results; existing restrictions need exact reproducible diagnostics. Affected tests, import/type checks and documentation must pass, with signed-off commits on `develop`. No push, compatibility layer or IR extension is included.

## Separate follow-up

Semantic IR correctness, independent SDK parity, Engine acceptance, installed artifacts, backend enforcement, generated applications and broader end-to-end verification are separate later work. Existing regressions must remain intact, but these broader audits are not finish-line gates for this goal. Baseline and namespace commits already exist; preserve those and the reviewed typed API rather than restarting the migration.
