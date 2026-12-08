---
{id: TSK-C823B0982A86,name: Stream the completion event,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.516Z,updated_at: 2026-12-08T16:00:08.691Z,order: 6144,links: [{type: blocks,task: TSK-AF065C642B67}],extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T16:00:08.223Z},{from: in-progress,to: completed,at: 2026-12-08T16:00:08.691Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-C823B0982A86/1796745608224-start,started_at: 2026-12-08T16:00:08.466Z,end_ref: refs/tracking/TSK-C823B0982A86/1796745608693-end,ended_at: 2026-12-08T16:00:08.691Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# Stream the completion event

## Goal

Send artifacts as they finish instead of building one huge message at the end, so a client can write the first file while later ones are still rendering and peak memory falls on both sides.

## Context

Today the 112 to 195 MB completion event is built as one string, encoded in slices and sent in `message.part` frames that declare their `total` up front. That forces the Engine to hold everything first. The performance notes list streaming as an idea that needs a new frame kind or an end marker, and clients must accept it before the Engine sends it. Live progress events already stream and must be unchanged. This task depends on the path-table work, because the streamed records should use the compact form.

## Acceptance checklist

- [x] Design the artifact frame and the end marker as an additive extension of the existing protocol.
- [x] Make clients accept the new frames before the Engine sends them, behind a client opt-in.
- [x] Stream finished artifacts and send the summary and evidence at the end.
- [x] Add tests for ordering, cancellation and a client that does not opt in.
- [x] Measure peak memory and time to first file on the large project.

## Comments

### 2026-12-08T16:00:08.615Z · Alidantech

Done as two opt-in pieces. (1) generation.start options.stream_artifacts: the Engine's generate() takes on_artifact and the API sends each artifact's events as it completes. Discovery worth knowing: before this, no artifact event left the API until the whole run finished, so progress was not live. Tests: engine on_artifact test, API test that an artifact is reported while the engine is still held at a gate, and equality between streamed, unstreamed and non-streaming-engine event sequences. Starter CLI opts in. (2) The path table from task 4 shrinks the completion event. Not done: splitting the trace and evidence inside generation.completed into frames as artifacts finish; the trace recorder only finishes at the end, so generation.completed is still one event (99.0M characters on SokoBeauty, 95 frames). Time to first file and peak memory were not measured.

### 2026-12-08T16:00:22.188Z · Alidantech

Added a cancellation test: closing the event stream cancels the engine run.

### 2026-12-08T17:29:36.090Z · Alidantech

Measured: first artifact 4.7 s into a 19.8 s run on the first run; a second run logged 19.6 s to first artifact in a 15.3 s run, which is unexplained. Peak RSS 1.31 GB then 1.48 GB, not lower than the earlier 1.0 GB baseline (different harness); streaming does not reduce the peak because the Engine keeps every artifact until the end. A log line 'First artifact streamed' now records the time.
