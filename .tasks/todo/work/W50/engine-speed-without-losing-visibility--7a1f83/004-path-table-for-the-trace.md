---
{id: TSK-FA786D411F33,name: Path table for the trace,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.397Z,updated_at: 2026-12-08T15:54:15.782Z,order: 4096,links: [{type: blocks,task: TSK-C823B0982A86}],extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:54:15.355Z},{from: in-progress,to: completed,at: 2026-12-08T15:54:15.782Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-FA786D411F33/1796745255356-start,started_at: 2026-12-08T15:54:15.596Z,end_ref: refs/tracking/TSK-FA786D411F33/1796745255784-end,ended_at: 2026-12-08T15:54:15.783Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# Path table for the trace

## Goal

Stop repeating the same path strings thousands of times in the trace. Each schema and operation path is sent once and referred to by number, while every explanation stays complete and readable after decoding.

## Context

Inside the 78 MB trace, `requestedPaths`, `materializedPaths` and `context[].path` repeat the same paths for each of the 5452 artifacts, about 54 MB in total. JSON repeats every key and every string, so repeated paths are the largest single waste. A path table at the top of the evidence, with entries referring to it by index, removes that waste. This is an additive change to `v1alpha1` and must come with a decoder that expands the table, so `why` and `explain` output is unchanged for people.

## Acceptance checklist

- [x] Design the path table and the index references in the evidence and trace records.
- [x] Implement the encoder in the Engine and the decoder in the starter CLI and SDK clients.
- [x] Prove with a test that decoded evidence equals the old expanded evidence.
- [x] Confirm `why <path>` and `explain change` output is identical.
- [x] Measure the trace size and the completion event size and record them in the performance notes.

## Comments

### 2026-12-08T15:54:15.717Z · Alidantech

Done as an opt-in wire option (generation.start options.path_table), so the typed Engine contracts and older clients are untouched. Encoder in api protocol/encoding.py (also fixed: the authored-build route rebuilt GenerationStart and dropped new flags; it now uses dataclasses.replace). Decoder in the starter CLI parsers.ts. Tests: API 114 pass, CLI 171 pass; expansion equals the plain trace. SokoBeauty completion event 127.7M to 99.0M characters (122 to 95 frames); output unchanged ('Generated output already matches the workspace'). The gain is smaller than the 54 MB estimate in the notes, which was for an earlier project; the remaining size is elsewhere in the trace and evidence artifacts.
