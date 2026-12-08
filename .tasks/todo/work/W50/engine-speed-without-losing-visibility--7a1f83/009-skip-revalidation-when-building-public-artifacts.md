---
{id: TSK-49C5C6ADD946,name: Skip revalidation when building public artifacts,type: task,status: archived,priority: medium,created_at: 2026-12-08T15:11:30.695Z,updated_at: 2026-12-08T18:05:55.981Z,order: 9216,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T16:14:38.989Z},{from: in-progress,to: completed,at: 2026-12-08T16:14:39.812Z},{from: completed,to: archived,at: 2026-12-08T18:05:55.981Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-49C5C6ADD946/1796746478992-start,started_at: 2026-12-08T16:14:39.292Z,end_ref: refs/tracking/TSK-49C5C6ADD946/1796746479815-end,ended_at: 2026-12-08T16:14:39.813Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# Skip revalidation when building public artifacts

## Goal

Avoid validating data that is already known to be valid when the public planned artifacts are built, which costs about one second for 5452 artifacts.

## Context

`PlannedArtifact.model_validate` runs the checks again, including the `LogicalPath` checks, for paths the planner just produced. Building with `model_construct` would skip them, which is only safe when those paths are guaranteed valid at that point. The Engine already keeps frozen shared objects per artifact and caches `parse_path`, so most of the work is done once. The change must not weaken validation of anything that comes from outside the Engine, so it applies only to objects the planner builds from already validated parts.

## Acceptance checklist

- [x] Identify where public artifacts are built and which fields the skipped checks cover.
- [x] Prove each such field is already validated upstream, or keep the check for that field.
- [ ] Switch to unchecked construction only on the proven path.
- [ ] Add tests that invalid external input is still rejected.
- [ ] Measure the saving and confirm identical plan bytes.

## Comments

### 2026-12-08T16:14:39.619Z · Alidantech

Measured and dropped. Cold cost of building public artifacts is about 52 microseconds per artifact (1110 planned artifacts of the nestjs pack case, plans rebuilt each time so the per-object memo does not hide it), so about 0.28 s for 5452 artifacts and under 0.4 s for the 7000+ in SokoBeauty: roughly 3 percent of a 10 s generate, not the 1 s estimated in the notes (later calls are memoised at 0.7 microseconds). Skipping validation would also drop the LogicalPath checks on source and path, which are the traversal guard, so the saving does not justify the risk. Nothing changed.

### 2026-12-08T18:05:55.900Z · Alidantech

Dropped by decision: measured about 0.28 s for 5452 artifacts out of a 10 to 14 s run, and unchecked construction would give up the path validation. Archived unbuilt.
