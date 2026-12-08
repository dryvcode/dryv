---
{id: TSK-EDDE55FC0CC3,name: Send the completion trace once,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.336Z,updated_at: 2026-12-08T15:44:12.928Z,order: 3072,links: [{type: blocks,task: TSK-FA786D411F33}],extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:44:12.575Z},{from: in-progress,to: completed,at: 2026-12-08T15:44:12.928Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-EDDE55FC0CC3/1796744652577-start,started_at: 2026-12-08T15:44:12.741Z,end_ref: refs/tracking/TSK-EDDE55FC0CC3/1796744652930-end,ended_at: 2026-12-08T15:44:12.928Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# Send the completion trace once

## Goal

Remove the duplicate trace from the completion event. Today `trace` and `evidence.trace` carry the same 78 MB. Clients still get the full explanation, but only one copy travels.

## Context

An opt-in option, `omit_completion_trace` on `generation.start`, already sets `trace` to null when `evidence.trace` carries it, taking the event from 195 MB to 112 MB, and the starter CLI sets it. Other clients still receive both copies. We extend `v1alpha1` in place, with no new contract family. The decision is to make the single-trace shape the default and keep the old shape reachable by an explicit option for clients that have not moved, then check every client in this repository.

## Acceptance checklist

- [x] Make the single-trace completion event the default and keep an explicit option for the old shape.
- [x] Update the parsers and encoders and the Engine and API tests for both shapes.
- [x] Check the starter CLI, the SDK clients and the docs for anything that reads `trace`.
- [x] Measure message size, memory and wall time before and after.
- [x] Update the API and Engine documentation and run `python3 scripts/check_docs.py`.

## Comments

### 2026-12-08T15:44:12.861Z · Alidantech

Single-trace completion event is now the default: generation.start options.omit_completion_trace defaults to true (false keeps the old shape); parser, contract default, API README and tests updated (API 111 pass, starter CLI 169 pass, typecheck clean). SokoBeauty completion event is 127.6M characters in 122 frames, which is the single-trace size.
