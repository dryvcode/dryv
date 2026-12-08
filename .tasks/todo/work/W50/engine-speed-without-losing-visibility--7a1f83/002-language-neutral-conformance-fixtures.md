---
{id: TSK-8B4F1F5BF56C,name: Language-neutral conformance fixtures,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.280Z,updated_at: 2026-12-08T15:42:58.148Z,order: 2048,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:15:29.456Z},{from: in-progress,to: completed,at: 2026-12-08T15:42:58.148Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-8B4F1F5BF56C/1796742929461-start,started_at: 2026-12-08T15:15:29.643Z,end_ref: refs/tracking/TSK-8B4F1F5BF56C/1796744578149-end,ended_at: 2026-12-08T15:42:58.148Z,summary: {files: 78,insertions: 1753,deletions: 401}}]}}}
---

# Language-neutral conformance fixtures

## Goal

Freeze Engine behaviour as test cases that do not depend on the language the Engine is written in, so every speed change in this wave, and any later port, can be proven to give the same answers.

## Context

The Engine has about 988 tests and the repository has example projects such as quickstart and rpc-daemon, plus pack fixtures. Today they run only against the Python Engine. A conformance case is a virtual workspace as input and, as output, the diagnostics, the plan and the digests of the artifacts. The existing equality checks in the performance notes (all artifact contents, the plan bytes, the completion event ignoring timing) become the first cases. The Template Server conformance suite in `source/plugins/templating/_conformance` is the model for how to describe cases.

## Acceptance checklist

- [x] Define a small case format: workspace files in, expected diagnostics, plan and artifact digests out.
- [x] Export cases from the quickstart, rpc-daemon and pack fixture projects.
- [x] Add a runner that checks the Python Engine against every case.
- [x] Add the large project as an opt-in case with digests only, so the repository stays small.
- [x] Document how to add a case and how to run the suite in the Engine README.

## Comments

### 2026-12-08T15:37:23.923Z · Alidantech

Done: case format, 16 cases (quickstart, rpc-daemon, 10 pack fixtures, two negative cases) with validate and plan expectations, runner at engine tests/conformance, README at source/engine/conformance. Results are stable across PYTHONHASHSEED values; a changed expectation fails. Not done: large-project opt-in case (SokoBeauty is TypeScript authored and needs a compiled IR first) and rendered-content digests (need Template Servers; pack tests cover them).

### 2026-12-08T15:43:05.529Z · Alidantech

Closed with item 4 (large-project case) not done: SokoBeauty is TypeScript authored and needs a compiled IR first.

### 2026-12-08T17:29:36.270Z · Alidantech

Large-project case NOT built. The SokoBeauty workspace is authored in TypeScript, so its Runtime IR exists only after a build (build --ir-out) and its packs come from a git checkout the in-process runner cannot read. Assembling a self-contained, digests-only workspace needs an export step that does not exist yet. Left open.

### 2026-12-08T18:20:08.398Z · Alidantech

Built: an opt-in case large-sokobeauty (external_project_env), a developer aid DRYV_API_DUMP_PROJECT that writes the exact project an Engine receives, digests-only expected file (7230 artifacts), skipped unless DRYV_CONFORMANCE_LARGE_PROJECT is set. README updated.
