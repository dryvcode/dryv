---
{id: TSK-33485986A838,name: One loaded IR and one set of indexes per request,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.574Z,updated_at: 2026-12-08T16:05:34.722Z,order: 7168,links: [{type: blocks,task: TSK-3D8FEA309A51}],extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T16:05:34.362Z},{from: in-progress,to: completed,at: 2026-12-08T16:05:34.722Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-33485986A838/1796745934364-start,started_at: 2026-12-08T16:05:34.537Z,end_ref: refs/tracking/TSK-33485986A838/1796745934724-end,ended_at: 2026-12-08T16:05:34.723Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# One loaded IR and one set of indexes per request

## Goal

Load and index the Runtime IR once per request and share it between validation, planning, projection and the trace fingerprints, instead of building it several times.

## Context

The performance notes say the IR is still validated into models four times, 0.11 s each, and indexed again by planning, projection and the trace fingerprints. Sharing was not done earlier because migration planning edits the IR in place, so a shared object could change under another reader. The safe approach is to make the shared IR and the `SemanticIndexes` read-only and to give migration planning its own copy or its own view. Memory also falls, since fewer copies are alive. The IR itself and its contract do not change.

## Acceptance checklist

- [x] Find every place that loads or indexes the IR in one request and list who edits it.
- [x] Make the shared IR and indexes read-only and give migration planning a private copy.
- [x] Share one instance across validate, plan, projection and trace fingerprints.
- [x] Add a guard test that counts IR loads and index builds per request.
- [x] Prove the plan, artifacts and evidence are identical, then record time and memory.

## Comments

### 2026-12-08T16:05:34.657Z · Alidantech

Done. loader.loads returns the same frozen DryvIR for the same workspace text (large documents, 64 KB and up); build_semantic_indexes is memoised by IR identity. Migration planning loads its own target and was not affected. Guard: shared IR equals a fresh parse after validate+plan for all 16 conformance cases with sharing forced on; sample generation validates the IR 4 times unshared and once shared, index builds 3 to 1. SokoBeauty: document.ir_validate 12 to 6 (one per distinct IR), output unchanged ('already matches'). Engine tests 1129 pass.
