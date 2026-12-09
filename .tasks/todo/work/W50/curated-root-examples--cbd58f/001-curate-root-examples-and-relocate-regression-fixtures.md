---
{id: TSK-BAD9063E4D90,name: Curate root examples and relocate regression fixtures,type: task,status: completed,priority: medium,created_at: 2026-12-09T04:18:05.957Z,updated_at: 2026-12-09T04:34:17.927Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-09T04:18:13.281Z},{from: in-progress,to: completed,at: 2026-12-09T04:34:17.927Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-BAD9063E4D90/1796789893300-start,started_at: 2026-12-09T04:18:16.477Z,end_ref: refs/tracking/TSK-BAD9063E4D90/1796790857930-end,ended_at: 2026-12-09T04:34:17.927Z,summary: {files: 547,insertions: 3936,deletions: 15534}}]}},attachments: [{kind: file,name: dryv-pack-preservation.json,path: attachments/TSK-BAD9063E4D90/dryv-pack-preservation.json,size: 1528,added_at: 2026-12-09T04:27:31.915Z,added_by: Alidantech},{kind: file,name: dryv-example-consumer-map.json,path: attachments/TSK-BAD9063E4D90/dryv-example-consumer-map.json,size: 4906,added_at: 2026-12-09T04:34:17.596Z,added_by: Alidantech}]}
---

# Curate public examples and preserve regression ownership

## Goal

Replace the sprawling sdk/_examples collection with exactly three root example packs and two readable projects. The retained packs are fastapi-backend, zod and postgresql; quickstart and coordinated are the only public projects. Remove the proofs directory while preserving meaningful author, compiler, Engine, CLI and template-server regression evidence under their owning tests.

## Context

The existing collection contains independent semantic fixtures, typing consumers, capability inventories, conformance inputs and generated-application checks. These cannot simply be deleted with the demonstrations. First establish baseline checks and classify consumers; relocate necessary fixtures and checks, remove unexercised demonstration content and update maintained links, launchers, package workspaces, formatting and editor paths. Keep SDK scripts in place, use production namespace imports, preserve main-only workflow triggers and avoid semantic changes to the Author, Compiler and IR. The two public projects must use only the retained packs, including migration-pack configuration for PostgreSQL. Sourceit and unrelated local edits are outside this task. No commit or push is authorized.

## Acceptance checklist

- [x] Record baseline results and map example consumers to retained projects, owning test fixtures or removed demonstrations.
- [x] Preserve author/compiler capability and typing evidence and relocate Engine/CLI/template regressions before deleting proofs.
- [x] Build root examples with exactly three packs and two projects, production Python entrypoints and coordinated TypeScript equivalents.
- [x] Update runners, paths, configuration, lockfiles, documentation and structural regressions with no obsolete maintained paths.
- [x] Compile projects, compare semantics, generate retained packs, run affected tests and full repository checks, recording limitations explicitly.

## Comments

### 2026-12-09T04:24:49.812Z · Alidantech

Baseline bun run check passed before relocation. All 16 removed public packs have existing counterparts or preserved source in the separate packs repository; differing implementations accepted by owner. Retained independent Python capability/typing/semantic fixtures under compiler tests, eight exercised conformance packs under Engine fixtures, RPC and IR-only acceptance inputs under Engine fixtures, and core journey under CLI fixtures. Public quickstart and coordinated now compile through actual Python subprocesses; both coordinated TypeScript roots match semantic digests.

### 2026-12-09T04:32:45.545Z · Alidantech

Verification: all 47 relocated subprocess roots pass and every compiled document digest matches the pre-move report; 789 consumer tests and all 226 marked-invalid lines pass in both typecheckers. Both public projects typecheck, compile, match coordinated language digests and generate identically on repeat. All three public pack checks pass. Core journey generated 30 artifacts and passed both generated HTTP tests, then retained its existing Engine explanation assertion failure: expected semantic property cause core.DisplayName is absent while context causes are present. No Engine semantics or assertion were changed; recorded in fixture README. Repeat public generation exposed a separate receipt deserialization bug, fixed at the CLI storage boundary with a previously failing regression. Conformance mounts and fixture-discovery exclusions now pass their targeted checks.

### 2026-12-09T04:34:17.668Z · Alidantech

Final bun run check passed. Follow-up format checks, docs (128 checked), import checks, task validation and 28 path-sensitive Engine tests passed after final path-constant cleanup. Independent entrypoint baseline is byte-identical; capability checklist differs only in two location references. Public tree has exactly three manifests and two projects, no sdk/_examples or proofs tree. Full compilation/generation and removed-pack preservation maps attached. Optional live database scenarios were not run without a disposable server. Core journey explanation assertion failure is documented, not claimed as a confirmed pre-change baseline result. All changes, including preserved pack archives, remain uncommitted/unpushed.
