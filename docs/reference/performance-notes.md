---
{
  id: DOC-REFERENCE-PERFORMANCE-NOTES,
  name: "Engine performance notes",
  type: documentation,
  extra:
    {
      status: draft,
      updated: 2026-12-04,
      code:
        [
          source/engine/python/engine/src/dryv/modules/generation,
          source/engine/python/api/src/dryv_api,
        ],
    },
}
---

# Engine performance notes

What was measured on a large contract, what was changed, what it bought, and what was left. The numbers are from one machine (Linux, one Engine process, Python 3.12) and are meant for comparing before and after, not as a guarantee.

## What was measured

A SokoBeauty-shaped project: the API application's Runtime IR (318 operations, 802 schemas, a 1.8 MB YAML document), five pack activations (types, class-validator DTOs, the NestJS server, a persistence pack and an SDK pack) and seven destinations. It plans 5452 artifacts. The IR was compiled from the project's TypeScript contracts with the repository's TypeScript compiler into a scratch directory; the project itself was only read.

The run is one `generate` over the WebSocket (`/v1/generate`) against a freshly started Engine with its four Template Servers, read by a small client that records when each event arrives. "Cold" means a new Engine process, so no cache survives from an earlier request. Phase times are the ones the Engine logs (`validate`, `plan`, `render`, `total`); the log's `total` excludes building the trace recorder (about 1.4 s, see [Where the time goes now](#where-the-time-goes-now)).

Equality checks used after every change: the content of all 5452 artifacts, the `/v1/plan` response (byte for byte) and the `generation.completed` event (compared as JSON, ignoring the timing metrics), for the SokoBeauty project and for the `quickstart` and `rpc-daemon` projects and the class-validator, typeorm, zod and dart-client-sdk pack fixtures. Nothing differed at any step. The Runtime IR is not touched by any of these changes.

## Result

| Measure (SokoBeauty, cold)           | Before    | After                     |
| ------------------------------------ | --------- | ------------------------- |
| `validate`                           | 1.44 s    | 1.46 s                    |
| `plan`                               | 2.26 s    | 1.37 s                    |
| `render` (context, templates, trace) | 27.5 s    | 10.7 s                    |
| Engine log `total`                   | 29.9 s    | 12.1 s                    |
| Client wall time, one `generate`     | 39.0 s    | 18.8 s                    |
| `/v1/plan` request (3 runs)          | 4.6-4.9 s | 3.7-4.2 s                 |
| Engine peak resident memory          | 1.16 GB   | 1.13 GB                   |
| Engine test suite (988 / 1010 tests) | 4.1 s     | 4.0-4.2 s (22 more tests) |

`validate` is dominated by parsing the 1.8 MB YAML once (0.94 s). Memory did not move: it is set by the 175 MB completion event and the objects behind it, which none of the changes touched.

## What was changed

Each change was measured alone (Engine `total`, cold, before then after the commit) and kept only with a gain and identical output.

| #   | Hot spot (share of Engine main-thread time before)                                                                                                                                      | Change                                                                                                                                                                         | Gain                                                        |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------- |
| 1   | HTTP to the Template Server: 24% in a failing `import sniffio` that httpcore runs for every request, plus a new connection per render                                                   | Analysis and render requests use one keep-alive aiohttp session; discovery and session open stay on httpx.                                                                     | 30.5 s to 24.6 s                                            |
| 2   | Template snapshots: 22% hashing. Every artifact scanned all 5452 planned artifacts, re-read and re-hashed every resource of its pack, and re-hashed the whole snapshot for its identity | Resources are collected once per (pack, template) per plan, snapshots shared per root and provider, snapshot identity kept per object.                                         | 24.6 s to 20.4 s                                            |
| 3   | The render context was dumped and hashed three times per artifact (cache key, trace, wire); the cache key also dumped the whole snapshot and requirements                               | One context digest per projection, shared by the cache key and the trace; snapshot and requirement digests kept per object.                                                    | 20.4 s to 18.4 s                                            |
| 4   | `posixpath.relpath` calls `getcwd` for every relative path (9%)                                                                                                                         | Paths are rooted at `/` first; same answer for workspace paths.                                                                                                                | about 0.3 s (the thread was waiting on the Template Server) |
| 5   | The Runtime IR was parsed four times per generation (validate, plan, trace, projection)                                                                                                 | The decoded payload of large documents is kept as JSON text (only if it survives a JSON round trip) and decoded again for each caller, so callers still get their own objects. | 18.4 s to 15.7 s (`plan` 2.3 s to 1.35 s)                   |
| 6   | Per artifact: requirements validated again, request tree compiled again, public `PlannedArtifact` rebuilt about four times                                                              | All three kept per frozen shared object; `parse_path` cached.                                                                                                                  | 15.7 s to 13.0 s                                            |
| 7   | Import-root and relative path arithmetic repeated for every importing artifact                                                                                                          | `lru_cache` on the two pure functions.                                                                                                                                         | 13.0 s to 12.3 s                                            |
| 8   | `generation.completed` carries the same trace twice (78 MB of 175 MB)                                                                                                                   | Dumped and encoded once, spliced in twice.                                                                                                                                     | wall 19.4 s to 18.9 s                                       |

Guards that do not depend on machine speed are in `tests/modules/generation/test_planning_cost_guards.py`, `tests/modules/semantic/loading/test_loader.py` and `source/engine/python/api/tests/server/test_completed_encoding.py`: they count how often the work runs or compare the spliced message with the plain one.

### Caches and their limits

The changes add caches that follow the existing rule (see [Performance notes in the Engine README](../../source/engine/python/engine/README.md)): each is keyed by object identity or by a pure function's arguments, holds what it is keyed by so identities are not reused, and assumes the IR, plan and workspace of a request are not edited while it runs. The per-object ones (`dryv/modules/generation/memo.py`) restart when they pass 4096 entries (16384 for public artifacts); the payload cache keeps the last four large documents. A long-lived Engine therefore keeps the last plan's objects alive until the next one replaces them.

## Where the time goes now

Profiles used a sampling thread (main thread only, so it under-counts C code such as `json.dumps`) and `cProfile` (which inflates small calls roughly 2x). Shares below are rough.

- **Context projection, about 40% of `render`.** Per artifact: projecting schemas and operations again (`project_schema`, about 25% of projection), generated dependency addressing, `_materialized_paths` and the evidence records.
- **Trace, about 15%:** `record_rendered` per artifact (determinants, replay digests) and 1.4 s at the start to build the recorder (public artifacts, IR load, fingerprints, pack digests), which the logged `total` leaves out.
- **Completion event: 2.0 s to encode and 0.5 s to send 175 MB**, after the work is done. Of that, 90 MB is `evidence.trace` content per artifact and 12 MB the planned artifacts again.
- **Validation and planning, about 3 s per generate:** one YAML parse of the IR (0.94 s) is the floor with YAML input; the rest is model construction and the rules.
- **Template Servers are not the limit.** In a run part-way through this work (Engine `total` 18 s), Jinja used 6.5 s of CPU for the whole run and Handlebars 0.2 s; the Engine used 26 s. The Engine main thread is the bottleneck, and while it works it blocks the event loop (a client with a 20 s WebSocket ping times out; the first measurement run hit this).

## Ideas not implemented

Ordered by expected gain; none needs a change to the Runtime IR.

1. **Project contexts in worker processes.** Projection is pure Python on one thread (the GIL), and is the largest part of `render`. A process pool keyed by artifact would scale with cores; the cost is sending the project and plan to each worker once and the context back as JSON (already its final form). Needs care for determinism of trace order, which is already consumed in plan order.
2. **Cache schema and operation projections across artifacts.** The same schema is projected for many artifacts with the same requested subtree. A cache keyed by (subject, request subtree) would remove most `project_schema` work; it needs a proof that the projection depends on nothing else in the session (it reads `session.artifact` for some fields).
3. **Send the IR as JSON.** The CLI already has the compiled IR in memory; sending `dryv.ir.json` (or JSONL) instead of YAML takes `validate` from 1.45 s to about 0.5 s. JSON is a supported document format today.
4. **Slim the completion event.** `evidence.trace` repeats `trace` (fixed on the encoder side, still 78 MB on the wire), and per-artifact context evidence is 54 MB. A protocol option to omit the duplicate, or to send evidence only on request, would cut 100 MB and the peak memory with it. This changes the wire contract, so it needs the clients' agreement.
5. **Stream the completion event** instead of building one 175 MB string; peak memory would fall from 1.1 GB to a few hundred MB.
6. **Skip validation when building public artifacts.** `PlannedArtifact.model_validate` costs about 1 s per 5452 artifacts. `model_construct` would skip the checks `LogicalPath` does, so it is only safe if those paths are already known valid at that point.
7. **Share one loaded IR and one `SemanticIndexes` per request.** The IR is still validated into models four times (0.11 s each) and indexed again by planning, projection and the trace fingerprints. The in-place edits made by migration planning are why this was not done blindly.
8. **Turn off WebSocket compression for loopback.** aiohttp compresses frames (`zlib compress`, about 1.5% of main-thread time); the CLI and the Engine are usually on the same host.
9. **Run planning and projection off the event loop** (executor or process) so the API stays responsive during a long generate.
10. **Raise or measure `_RENDER_CONCURRENCY` (64).** With the Engine as the bottleneck it likely does not matter; it should be revisited if projection moves to processes.

## Measuring again

Start the Engine with its Template Servers on ports that are free (`dryv-api serve --template-server <descriptor>`), send one `generation.start` over `/v1/generate` with the project as an in-memory workspace, and read the `[Generate] validate / plan / render / total` log lines. Restart the Engine between runs for cold numbers: a second run in the same process is faster (later requests find the Template Server connection and parsed documents warm). For hot spots, a sampler thread over `sys._current_frames()` and `cProfile` toggled by a signal were enough; no extra dependency is needed.
