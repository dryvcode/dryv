---
{id: TSK-E9599147E8AC,name: Add scoped authentication defaults to Python authoring,type: task,status: completed,priority: medium,created_at: 2026-12-09T01:25:30.779Z,updated_at: 2026-12-09T01:35:59.303Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-09T01:25:53.604Z},{from: in-progress,to: completed,at: 2026-12-09T01:35:59.303Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-E9599147E8AC/1796779553607-start,started_at: 2026-12-09T01:25:54.129Z,end_ref: refs/tracking/TSK-E9599147E8AC/1796780159308-end,ended_at: 2026-12-09T01:35:59.304Z,summary: {files: 20,insertions: 834,deletions: 10}}]}},attachments: [{kind: file,name: sourceit-adoption.patch,path: attachments/TSK-E9599147E8AC/sourceit-adoption.patch,size: 14339,added_at: 2026-12-09T01:35:58.894Z,added_by: Alidantech}]}
---

# Add scoped authentication defaults to Python authoring

## Goal
Let applications and groups declare authentication defaults once while retaining explicit operation overrides. Remove repetitive requirements from readable consumer authoring without changing canonical access contracts or implementing runtime authentication.

## Context
SourceIt repeats authenticated on thirty-nine operations and leaves its registration operation public. The existing SDK only stores a concrete boolean on each operation, so it cannot distinguish an omitted requirement from an explicit public override. Introduce snapshot-local resolution using operation override, nearest group ancestry, composing application default and the existing false fallback. Preserve policies, provision, consumption and transport as separate meanings. Shared operations have one canonical identity; conflicting effective defaults must fail with actionable diagnostics rather than depend on composition order. SourceIt currently pins a committed SDK revision; do not silently modify vendor source or create commits without authorization. Verify the consumer rewrite in an isolated copy with the updated checkout before changing its pin.

## Acceptance checklist
- [x] Add failing precedence, boolean validation, shared ownership and snapshot-isolation regressions.
- [x] Implement typed App and Group defaults and fresh snapshot resolution into existing operation access state.
- [x] Verify actual compiler capture, canonical meaning, consumer typing and independent equivalence.
- [x] Document examples and default behavior and verify the SourceIt rewrite without weakening its dependency pin.
- [x] Run applicable package, proof, import, typing, documentation and repository checks and record results.

## Comments

### 2026-12-09T01:30:52.735Z · Alidantech

Implemented typed App.authenticated and Group.authenticated with strict booleans and operation overrides. Snapshot resolution writes only existing access.authenticated fields into fresh state. New author regressions: 12 passing; author package: 120 passing; compiler subprocess equivalence compares independent per-operation declarations and matching semantic digests. All 46 public example roots compile; all 45 pre-existing document digests remain identical. A concrete SourceIt adoption patch at /tmp/sourceit-authentication-review/sourceit-adoption.patch is verified against its independent canonical baseline (39 protected, RegisterApp public) and all four packs generate zero differing files. SourceIt maintained files and vendor pin remain unchanged because the agreed plan requires a committed revision and previous instructions prohibit committing/pushing without authorization. Full repository checks are finishing; the initial run found only formatting in the new compiler test, now corrected.

### 2026-12-09T01:35:58.997Z · Alidantech

Final verification passed: bun run check completed successfully, including 786 proof tests, 216 deliberately invalid consumer lines rejected by both checkers, 120 author tests, 77 compiler tests, 1133 Engine tests (2 existing external-case skips), Python typechecks, import rules, orchestration checks and documentation validation (128 docs, zero problems). All 46 subprocess roots pass and existing 45 output digests are unchanged. SourceIt candidate preserves canonical equality and zero generated-output drift. Its formatted adoption patch is attached to this task. SDK implementation and review evidence are complete; applying the consumer patch awaits a committed SDK revision under the existing no-commit/no-push instruction. No maintained SourceIt source or vendor pin was altered by this authentication upgrade.
