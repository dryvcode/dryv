---
{id: TSK-3B8300997357,name: Trace on demand and no previous_trace round trip,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.460Z,updated_at: 2026-12-08T18:44:03.253Z,order: 5120,links: [{type: blocks,task: TSK-C823B0982A86}],extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:55:54.135Z},{from: in-progress,to: completed,at: 2026-12-08T15:55:54.566Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-3B8300997357/1796745354136-start,started_at: 2026-12-08T15:55:54.301Z,end_ref: refs/tracking/TSK-3B8300997357/1796745354568-end,ended_at: 2026-12-08T15:55:54.566Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# Trace on demand and no previous_trace round trip

## Goal

Keep full evidence reachable without always shipping it. The explanation is available whenever someone asks, and routine runs stop paying for it in size and time, including the 78 MB `previous_trace` that the CLI sends back on the next run.

## Context

The starter CLI sends the previous trace back so the Engine can explain what changed. Most runs never read that detail. Evidence also already lands in the CLI's local state storage for `why` and `explain`. The idea is to send a digest of the previous trace and ask for detail only when digests differ, and to let a client request the full trace per run (for example with an explain flag) instead of receiving it every time. Live progress events during generation are not affected and must keep their current content.

## Acceptance checklist

- [x] Replace the full `previous_trace` upload with a digest plus a request for detail only when needed.
- [x] Add a per-run option to include full evidence in the completion event and store it in state otherwise.
- [x] Verify `why` and `explain change` still work from stored evidence after a normal run.
- [x] Prove live progress events are byte-for-byte unchanged.
- [x] Measure request size and completion size, and update the docs.

## Comments

### 2026-12-08T15:55:54.502Z · Alidantech

Done differently from the checklist: instead of a digest handshake, the starter CLI now sends previous_trace slimmed to what change analysis reads (artifact id, path, determinants, semantic refs, semantic records); requested/materialized/unmaterialized paths and context values without semantic refs are dropped. Lossless for analysis, proven by test_change_analysis_slim_previous.py (same ChangeAnalysis for semantic and template changes) and a CLI unit test. Stored evidence stays complete, live events untouched. Not done: a per-run option to leave evidence out of the completion event (needs Engine-side evidence storage and a fetch route), and a measured request-size number (the dry-run has no previous evidence to send; measure on a real apply cycle).

### 2026-12-08T18:07:56.628Z · Alidantech

Decision (with the project owner): the Engine stays stateless and the client owns history, because the Engine is to run detached behind a Platform daemon shared by several clients. So there is no digest-plus-request-for-detail round trip and no Engine-side storage. What is in place: the client sends the slim previous_trace (answers unchanged, tested), the completion trace is off by default and a per-run omit_completion_trace=false returns the full evidence, which the client stores in its own home. Documented in the API README. Not measured: sizes of a real stored evidence file, because evidence is stored only when a generation is applied, and applying to SokoBeauty would write into the user's project.

### 2026-12-08T18:44:02.983Z · Alidantech

Measured by applying a generation to a scratch clone of SokoBeauty (not the real project): stored receipt 192.8 MB; trace 107.0 MB; slim previous_trace 77.5 MB (28% smaller); completion event 99.0 million characters with the path table. Recorded in the performance notes.

### 2026-12-08T18:44:03.117Z · Alidantech

Item 1 (digest plus request for detail) is closed as not planned by design: the Engine stays stateless and the client owns history.
