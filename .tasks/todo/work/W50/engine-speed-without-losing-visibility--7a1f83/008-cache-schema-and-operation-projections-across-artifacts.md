---
{id: TSK-3D8FEA309A51,name: Cache schema and operation projections across artifacts,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.632Z,updated_at: 2026-12-08T16:14:01.427Z,order: 8192,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-08T16:14:00.933Z},{from: in-progress,to: completed,at: 2026-12-08T16:14:01.427Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-3D8FEA309A51/1796746440935-start,started_at: 2026-12-08T16:14:01.167Z,end_ref: refs/tracking/TSK-3D8FEA309A51/1796746441429-end,ended_at: 2026-12-08T16:14:01.428Z,summary: {files: 0,insertions: 0,deletions: 0}}]}}}
---

# Cache schema and operation projections across artifacts

## Goal

Stop projecting the same schema or operation again for every artifact that asks for the same part of it. Projection takes about 5.3 s of the 7.6 s render phase, so this is the largest single CPU saving available inside the Engine.

## Context

Many artifacts request the same subtree of the same schema, and the Engine recomputes the projection each time, `project_schema` being about a quarter of projection. A cache keyed by the subject and the requested subtree would remove most of that. The risk is that the projection reads other state, for example `session.artifact` for some fields, so those inputs must be part of the key or the cache would return wrong context. The existing caches follow the rule that each key is an object identity or the arguments of a pure function and holds what it is keyed by. This depends on the shared IR task.

## Acceptance checklist

- [x] List every input that projection reads and prove which ones affect the result.
- [x] Add the cache keyed by subject, requested subtree and every input that matters.
- [x] Add tests showing equal context digests with and without the cache.
- [x] Add a guard test that counts projections per unique request.
- [x] Measure render time and memory, and document the cache limits.

## Comments

### 2026-12-08T16:14:01.359Z · Alidantech

Built and verified, but no measurable speedup on SokoBeauty. Schema projections are shared across artifacts per (pack activation, IR identity, schema, request) and only when the request names no generated field and asks for no whole subtree (generated resolves against the artifact being rendered; the audit found no other per-artifact reads in the semantic projectors). DRYV_ENGINE_PROJECTION_CACHE=off|verify|on (default on); verify recomputes every hit: a full SokoBeauty run verified 1705 shared hits with no mismatch and output unchanged. Render time stayed within noise (9.1 to 10.1 s warm), so projection cost is elsewhere (generated dependency addressing, materialized paths, evidence records) and needs a profile before more caching. Trace metrics context.cache_hits/misses now count less work per artifact. Kept on by default because it is cheap and verified; remove if it never pays. Tests: 4 unit tests for the key and eligibility rules.

### 2026-12-08T18:20:07.951Z · Alidantech

Measured on SokoBeauty, two runs per setting: cache off render 15.8 and 10.6 s, peak RSS 1.31 and 1.57 GB; cache on render 16.7 and 10.5 s, peak RSS 1.31 and 1.54 GB. No gain and no memory difference. Limits are documented in the module docstring and the performance notes. Kept on because verify mode proved identical answers and it costs nothing.
