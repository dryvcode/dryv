---
{id: TSK-FF8F036F3DE9,name: Baseline profile and repeated-work counters,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.220Z,updated_at: 2026-12-08T15:42:57.750Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T15:15:29.130Z},{from: in-progress,to: completed,at: 2026-12-08T15:42:57.750Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-FF8F036F3DE9/1796742929132-start,started_at: 2026-12-08T15:15:29.325Z,end_ref: refs/tracking/TSK-FF8F036F3DE9/1796744577753-end,ended_at: 2026-12-08T15:42:57.750Z,summary: {files: 78,insertions: 1753,deletions: 401}}]}}}
---

# Baseline profile and repeated-work counters

## Goal

Know exactly where the time and memory go today before changing anything, so every later task can show a real before and after. The performance notes already describe a large project; this task reruns it on the current code and adds counters that expose any remaining repeated reading or parsing.

## Context

The large case plans 5452 artifacts from five pack activations. The notes record validate 1.46 s, plan 1.37 s, render 7.6 s and a 195 MB completion event, but the code has changed since. The notes also say earlier versions re-read and re-hashed pack resources per artifact and parsed the IR four times. We have not confirmed that nothing similar remains. Results go into `docs/reference/performance-notes.md`.

## Acceptance checklist

- [x] Run a cold generate on the large project and record phase times, client wall time, peak memory and message sizes.
- [x] Add counters for IR parses, pack resource reads and snapshot hashes per request, exposed in the log and in tests.
- [x] Record a file-access trace of one generate and list any file read more than once.
- [x] Write the baseline table into the performance notes with the machine and date.
- [x] Add guard tests that fail if a counter rises above the expected count.

## Comments

### 2026-12-08T15:24:11.757Z · Alidantech

Baseline on ~/Projects/sokobeauty/sokobeauty (generate --dry-run, scratch DRYV_HOME, dev Engine on 127.0.0.1:8750, Linux). Run 1 (cold): Engine total 18.98 s. Run 2 (same Engine, warm): validate 2.19 s, plan 4.81 s, render 21.86 s, total 24.27 s (slower than run 1; needs a repeat to separate noise from cache effects). Client wall time for generate --dry-run: 1m45s, most of it project actions (biome, prettier, install) after the Engine finishes. plan command: 33 s wall. Engine peak RSS about 1.0 GB. Packs come from a cached shallow git checkout, fetched once, not downloaded per run. Counters for IR parses, resource reads and snapshot hashes are not added yet.

### 2026-12-08T15:33:59.517Z · Alidantech

Counters added (work_counters.py; reported as trace metrics work.* and in the Generate log line). SokoBeauty, two more warm runs on a fresh dev Engine: total 14.01 s then 12.53 s (validate 0.81/0.93, plan 2.15/2.31, render 12.95/11.32), much faster than the earlier 18.98 s and 24.27 s runs, so run-to-run noise on this machine is large; use several runs and the counters, not one timing. Counts per generate: document.ir_validate=12 (the IR is validated into models 12 times, task 7 target), document.parse=43, document.payload_reuse=6, resource.read=210 (about 0.03 per artifact: pack resources are not re-read per artifact any more), digest.compute=90,063 to 90,312 (about 12 per artifact; check which are repeats before task 3 to 9 work). Sample-project guard limits: ir_validate<=4, resource.read<=14, digest<=30.

### 2026-12-08T15:43:05.466Z · Alidantech

Closed with item 3 (file-access trace) not done: strace is not installed here. The resource.read counter (210 reads, about 0.03 per artifact) stands in for it. Digest repeats (about 90,000, about 12 per artifact) still need checking; that is part of task 9 and 3 to 4 work.

### 2026-12-08T17:29:35.926Z · Alidantech

File-access trace taken with a Python audit hook (strace is not installed). The Engine process opens only 3 non-library files per generation: it never reads project or pack files. One file was read 10 times (the bundled dryv.typescript.yaml manifest); it is now cached. Details in the performance notes.
