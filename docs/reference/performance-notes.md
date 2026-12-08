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
          source/engine/python/engine/src/dryv/engine/modules/generation,
          source/engine/python/api/src/dryv/api,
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

| Measure (SokoBeauty, cold)                      | Before    | After                                               |
| ----------------------------------------------- | --------- | --------------------------------------------------- |
| `validate`                                      | 1.44 s    | 1.46 s                                              |
| `plan`                                          | 2.26 s    | 1.37 s                                              |
| `render` (context, templates, trace)            | 27.5 s    | 7.6 s                                               |
| Engine log `total`                              | 29.9 s    | 8.2-8.3 s                                           |
| Client wall time, one `generate`                | 39.0 s    | 13.7 s (12.1-12.4 s on later runs of one process)   |
| `/v1/plan` request                              | 4.6-4.9 s | 2.9-3.3 s                                           |
| Engine log `total` with opt-in worker processes | n/a       | 9.3-9.8 s (slower than without: see below)          |
| Engine peak resident memory                     | 1.16 GB   | 1.24 GB (garbage collector paused during a request) |
| Engine test suite (988 / 1019 tests)            | 4.1 s     | 4.8-4.9 s (31 more tests, one starts a real worker) |

`validate` is dominated by parsing the 1.8 MB YAML once (0.94 s). Memory is set by the 175 MB completion event and the objects behind it; pausing the garbage collector (row 13) costs about 100 MB more at the peak, and three generations in one process show no growth.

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

| 9 | A pinging client got no pong during a run: generation only sends, and aiohttp answers a ping only while something receives | A background reader drains the socket while a generation streams. | pong never (18 s) to under 0.5 s |
| 10 | Validation, planning and trace setup blocked the event loop for seconds (a pong waited 4.1 s at the start) | They run in worker threads (the parsed-document cache gets a lock). | worst wait at the start 4.1 s to 0.4 s; Engine total unchanged |
| 11 | The 175 MB completion event was encoded in one call that held the interpreter for about 2 s | Trace and planned artifacts are encoded in slices of 100 items with a pause between; the text equals the single-call text (tested). | worst wait at the end 1.9 s to 0.4 s |
| 12 | `trace` and `evidence.trace` are the same 78 MB | Opt-in `options.omit_completion_trace` on `generation.start`: `trace` is `null` when `evidence.trace` carries it. The starter CLI sets it. Without the option the message is unchanged. | 195 MB to 112 MB on the wire, memory 1.14 GB to 0.91 GB, wall 18.4 s to 17.4 s |
| 13 | The cyclic garbage collector rescanned a heap growing by millions of long-lived objects (the trace alone is over a million): disabling the trace records gained 2.7 s of 10.9 s, and so does pausing the collector | `gc_paused()` pauses it (counted, safe for concurrent requests) from the start of `Engine.generate` until the completion event is sent, and for `Engine.plan`; resumed, not forced, afterwards. | Engine total 12.2 s to 8.6-8.8 s, render 10.9 s to 7.9-8.2 s, wall 18.3 s to 14.1-14.4 s; `/v1/plan` 4.2-5.0 s to 2.9-3.3 s |
| 14 | The render cache key hashed the artifact's public form, snapshot and requirement digests and the context digest | A renderer receives only the snapshot and the context, so those two digests are the whole key (internal; the trace is unchanged). | render 7.9-8.15 s to 7.55-7.65 s (-5%) |

Tried and dropped for gaining under 3% of render time: serialising the template snapshot once per template in render requests (the 55 MB of render requests are small, 10 KB each, so no change), and building trace records with `model_construct` instead of validated constructors (no change once the collector no longer dominated). Rows 9 to 12 are about responsiveness and message size more than Engine time. The ping fix has a regression test (`test_a_client_ping_is_answered_while_generation_runs`, which fails without the reader), the encoder has an equality test against the single-call encoder, and the option has parser and encoder tests.

Guards that do not depend on machine speed are in `tests/modules/generation/test_planning_cost_guards.py`, `tests/modules/semantic/loading/test_loader.py` and `source/engine/python/api/tests/server/test_completed_encoding.py`: they count how often the work runs or compare the spliced message with the plain one.

### Caches and their limits

The changes add caches that follow the existing rule (see [Performance notes in the Engine README](../../source/engine/python/engine/README.md)): each is keyed by object identity or by a pure function's arguments, holds what it is keyed by so identities are not reused, and assumes the IR, plan and workspace of a request are not edited while it runs. The per-object ones (`dryv/modules/generation/memo.py`) restart when they pass 4096 entries (16384 for public artifacts); the payload cache keeps the last four large documents. A long-lived Engine therefore keeps the last plan's objects alive until the next one replaces them.

## The IR as JSON

The authored-build path already sends JSON: the Engine materialises a build's IR into the virtual workspace as `.dryv/runtime/<token>.ir.json`, so a TypeScript or Python authored project (SokoBeauty's own `dryv.yaml` uses TypeScript sources) never parses the IR as YAML. The 0.94 s YAML parse applies to projects whose usage points at a hand-written or exported `dryv.ir.yaml` (`type: ir`), which is also how the measurements above were taken. For those, the same IR as `dryv.ir.json` gives `validate` 0.58 s instead of 1.46 s with identical artifacts, plan and evidence; the project only has to name the JSON file, and no format or contract changes. Speeding up the YAML parse itself was tried (remembering the tag resolution of repeated scalars) and gained about 5%, so it was dropped.

## Where the time goes now

After row 13 a cold SokoBeauty generate is about 8.2 s in the Engine (1.46 validate, 1.37 plan, about 1.4 trace setup, 7.6 render less overlap) plus about 5 s outside it: request parse, and encoding and sending the 195 MB completion event (112 MB with `omit_completion_trace`). The sampling and `cProfile` shares below were taken before row 13 and overstate everything that allocates.

- **Context projection, about 5.3 s of the 7.6 s render** (the per-artifact `phase.context` metrics add up to 5.3 s of real CPU): projecting schemas and operations again (`project_schema`, about 25% of projection), generated dependency addressing, `_materialized_paths` and the evidence records.
- **Rest of the per-artifact path is small.** The render request is about 10 KB (55 MB in all for 5432 renders), the template analysis and render calls are mostly waiting on the Template Server, and Jinja used 6.5 s of CPU over the run, so Engine and server overlap. The cache key and trace records, which looked large in profiles, were mostly the collector (row 13).
- **Validation and planning, about 3 s per generate:** one YAML parse of the IR (0.94 s) is the floor with YAML input; the rest is model construction and the rules.
- **Completion event: about 2 s to encode and 0.5 s to send**, after the work is done.
- **The Engine no longer starves the connection:** validation, planning and trace setup run in threads and the large encodes yield, so the worst pong wait is about 0.5 s.

## Ideas not implemented

Ordered by expected gain; none needs a change to the Runtime IR.

1. **Make context projection cheaper per artifact** (5.3 s of the 7.6 s render). A cache of schema and operation projections across artifacts is the most promising; the per-artifact trace and render-request work is no longer worth chasing (rows tried and dropped above).
2. **Cache schema and operation projections across artifacts.** The same schema is projected for many artifacts with the same requested subtree. A cache keyed by (subject, request subtree) would remove most `project_schema` work; it needs a proof that the projection depends on nothing else in the session (it reads `session.artifact` for some fields).
3. **Slim the evidence further.** `evidence.trace` is still 78 MB: per artifact, `requestedPaths`, `materializedPaths` and `context[].path` repeat the same paths (54 MB of it). Sending evidence on request, or paths once, changes the contract. The CLI also sends the previous trace back (`previous_trace`, 78 MB) on the next run.
4. **Stream the completion event** instead of building one string: `message.part` frames declare `total` up front, so streaming needs a new frame kind or an end marker, which clients must accept first. Peak memory would fall further than the opt-in already did.
5. **Skip validation when building public artifacts.** `PlannedArtifact.model_validate` costs about 1 s per 5452 artifacts. `model_construct` would skip the checks `LogicalPath` does, so it is only safe if those paths are already known valid at that point.
6. **Share one loaded IR and one `SemanticIndexes` per request.** The IR is still validated into models four times (0.11 s each) and indexed again by planning, projection and the trace fingerprints. The in-place edits made by migration planning are why this was not done blindly.
7. **Turn off WebSocket compression for loopback.** aiohttp compresses frames (`zlib compress`, about 1.5% of main-thread time); the CLI and the Engine are usually on the same host.
8. **Raise or measure `_RENDER_CONCURRENCY` (64).** With the Engine as the bottleneck it likely does not matter; it should be revisited if projection moves to processes.

## Context projection in worker processes

Built (`projection_pool.py`), with a smaller gain than the profile suggested. The estimate in the earlier proposal (`total` 12.1 s to about 6.5 s) did not hold.

How it works: for a plan of 4000 or more artifacts the Engine starts worker processes in a background thread after planning (spawn; the parent waits on each new interpreter, about 0.7 s each, so this is off the event loop). Each worker plans the project itself and returns a fingerprint of the artifact order, which the parent compares with its own plan. Until the workers are ready, and for smaller plans, the Engine projects in-process exactly as before. Requests go to the workers in batches of 16 as `(artifact index, flattened requirements)`; the worker validates the requirements for the artifact's invocation, projects, and hashes the context, and the parent consumes results in plan order. A crash, a timeout, a mismatch or an unexpected error switches the rest of that request to in-process projection with a warning; output is unchanged. Projection errors are returned and raised in the parent as the same `ContextProjectionError`.

**Off by default** (decision after the measurements below: about 4% for about 700 MB). Opt in with `--projection-workers N` on `dryv-api serve`, `DRYV_ENGINE_PROJECTION_WORKERS`, or `create_engine(projection_workers=N)`; `min(4, CPUs - 1)` is the suggested value; 0 or 1 means in-process. The code and tests stay. Thresholds and test knobs: `DRYV_ENGINE_PROJECTION_MIN_ARTIFACTS` (default 4000) and `DRYV_ENGINE_PROJECTION_WAIT=1` (wait for the workers instead of projecting in-process meanwhile, so small projects go through them too).

Measured (SokoBeauty, cold, 5452 artifacts, 4 workers):

| Variant                                      | Engine `total` | `render` | Client wall | Notes                                                     |
| -------------------------------------------- | -------------- | -------- | ----------- | --------------------------------------------------------- |
| In-process (workers 0)                       | 12.2 s         | 10.85 s  | 18.3 s      |                                                           |
| Workers started after planning (kept)        | 11.7 s         | 10.25 s  | 18.6 s      | workers ready about 5 s in; about 700 MB of worker memory |
| Workers started before validation (not kept) | 11.0 s         | 9.4 s    | 18.0 s      | a 3315-artifact plan then paid +1.3 s (11.8 s to 13.2 s)  |

After the collector was paused (row 13), opt-in workers made generation slower on this project (Engine total 9.3-9.8 s against 8.2-8.3 s without them), because the Engine process no longer pays the collector cost the workers had offloaded and still pays for starting four interpreters; this confirms leaving them off. A 3315-artifact plan starts no workers and took 11.8 s either way (before row 13). Quickstart and rpc-daemon never reach the threshold.

Why the gain is small: the parent's own work per artifact is most of `render`. Projection itself was about 1.5-2 s of the 10.85 s (the `cProfile` shares overstated it by about 2x), and offloading it left the template analysis, the render request (the whole template snapshot is serialised and sent for every artifact), the render cache key and the trace records on one thread. Two mistakes found on the way, both fixed: passing the validated requirements to a worker cost about 1 ms to pickle per call (slotted frozen dataclasses), so only the flat path strings travel now; and a process pool costs the parent about as much per call as one projection, so calls are batched.

Equality gate: artifacts, `/v1/plan` and the `generation.completed` event are identical with workers off, with the default, with the pool forced on (2 workers, waiting for them) for SokoBeauty and every example and pack fixture used above, and with a worker killed mid-run (the fallback warning is logged and the output is unchanged). Unit tests cover equality with in-process results in any order (in-process executor, and one real worker process), the failure fallback logging once, a plan mismatch, readiness, and the worker-count setting; they add about 0.8 s to the Engine suite (4.2 s to 5.0 s), nearly all of it one real interpreter.

`validate` and `plan` were not moved to the pool: each is one computation, not a set of independent items, so workers would need the work split first, and the 1.4 s each is a single pass over the IR; there is no measured gain to chase there.

What would help next (not done): the parent's per-artifact path. Serialising the template snapshot once per template instead of per request (memoised JSON spliced into the request), moving `record_rendered` digests and the render cache key into the workers, and sending render requests from the workers would shift most of the remaining serial work. That is the next measurement to make before adding more processes.

## Baseline for the visibility-preserving wave (2026-12-08)

A second baseline, taken before the wave that removes repeated work and slims the completion event while keeping every progress event and the full trace. Project: the SokoBeauty repository itself (TypeScript contracts, `generate --dry-run` through the starter CLI, one dev Engine with its four Template Servers, Linux). The project has grown since the first table: the plan lists more than 7000 files.

| Run (warm Engine) | `validate` | `plan` | `render` | Engine `total` |
| ----------------- | ---------- | ------ | -------- | -------------- |
| 1 (first)         | 0.84 s     | 2.07 s | 13.35 s  | 14.41 s        |
| 2                 | 0.91 s     | 2.30 s | 9.51 s   | 10.60 s        |
| 3                 | 0.90 s     | 2.19 s | 9.30 s   | 10.44 s        |

Earlier single runs on the same machine gave 18.98 s (cold) and 24.27 s, so one timing is not evidence: use several runs and the counters below. Client wall time for the whole `generate --dry-run` is about 1 min 45 s, nearly all of it the project's own actions (biome, prettier, installs) running after the Engine finishes. The Engine's peak resident memory is about 1.0 GB. The completion event, sent with `omit_completion_trace`, is 127.6 to 127.7 million characters in 122 frames.

Counted work per generation (`work.*` metrics in the trace and the `work` entry of the `[Generate]` log line; `dryv/engine/work_counters.py`):

| Count                    | SokoBeauty   | Meaning                                                                 |
| ------------------------ | ------------ | ----------------------------------------------------------------------- |
| `document.ir_validate`   | 12           | the Runtime IR validated into models (the sample project: 4)            |
| `document.parse`         | 43           | documents parsed from text                                              |
| `document.payload_reuse` | 6            | large documents decoded again from the cached JSON text                 |
| `resource.read`          | 210          | workspace text reads, about 0.03 per artifact: no per-artifact re-reads |
| `digest.compute`         | about 90,100 | sha256 digests, about 12 per artifact; not yet checked for repeats      |

After sharing one typed IR per request and one set of selection indexes per IR (the loader returns the same frozen `DryvIR` for the same workspace text; `build_semantic_indexes` is memoised by IR identity), `document.ir_validate` on SokoBeauty fell from 12 to 6 (one per distinct IR file) and the sample project's index builds from 3 to 1. A guard test (`tests/modules/semantic/loading/test_shared_ir.py`) forces sharing on for every conformance case and checks that each shared IR still equals a fresh parse after validation and planning, so nothing edits it in place.

Packs are not downloaded per run: they come from a shallow git checkout cached once under the CLI's cache folder. A file-access trace was not taken (`strace` is not installed here); the counters stand in for it and show no repeated resource reads.

Guard tests for the counts are in `tests/integration/test_work_counters.py`; they pin today's counts for the sample project and fail if a count rises.

## Outcome of the visibility-preserving wave (2026-12-08)

Same project and method as the baseline above. Every progress event, the trace and the evidence are still delivered.

| Run (Engine `total`)            | Cold   | Warm   | Notes                                     |
| ------------------------------- | ------ | ------ | ----------------------------------------- |
| HTTP Template Servers (default) | 14.7 s | 11.1 s | within the baseline range of 10 to 14 s   |
| Stdio Template Servers (opt-in) | 28.2 s | 12.9 s | no speedup; no port and no discovery race |

Run-to-run noise on this machine is about 5 s, as large as most single effects, so each change was judged by counted work first and by time second.

Kept:

- Opt-in and default trace trimming: the completion event no longer repeats the trace unless asked (`omit_completion_trace`), and `path_table` shrinks it from 127.7 to 99.0 million characters.
- Streamed artifacts (`stream_artifacts`): `artifact.*` events leave the API as each file renders, so progress is live; before, nothing left the API until the run finished. The starter CLI shows a live count and still writes only after the whole set has arrived, so conflict checks and stale deletes keep their all-or-nothing behaviour.
- One typed IR and one set of indexes per request (validations 12 to 6 on SokoBeauty).
- Work counters and the conformance cases (`source/engine/conformance`), which pin behaviour before any further change.
- Stdio transport for the Jinja, Handlebars and Liquid servers, selected with `DRYV_TEMPLATE_TRANSPORT=stdio`. HTTP stays the default and is always used for a remote `url`.

Tried and dropped:

- Cross-artifact projection cache: correct (1705 shared hits checked in verify mode) but no measurable gain. With the cache off and on, two runs each gave render 15.8 and 10.6 s against 16.7 and 10.5 s, and peak resident memory 1.31 and 1.57 GB against 1.31 and 1.54 GB. It shares only schema projections whose request stays inside the semantic model (never one that names `generated` or asks for a whole subtree), lives for one generation, and is controlled by `DRYV_ENGINE_PROJECTION_CACHE` (`off`, `verify`, default on).
- Skipping path validation for artifacts: about 0.28 s for 5452 artifacts, not worth losing the check.
- In-process Jinja renderer: it would serialise Jinja CPU with the Engine's, while two processes overlap today; the stdio subprocess keeps the overlap.
- WebSocket compression off on loopback, and render concurrency 16 or 256 instead of 64: no clear gain over noise (compression off 14.8 and 19.0 s; concurrency 16 gave 23.1 and 12.6 s, 256 gave 18.4 and 13.3 s), so both were reverted.

Remaining hot spots, for the Later tier: rendering is still about 80% of the Engine total (about 9 to 13 s for 5452 artifacts, mostly Template Server work and context projection); about 90,000 digest computations per run have not been checked for repeats; the 99 million character completion event is still large; the client's own format actions take about a minute after the Engine finishes.

### Follow-up measurements (2026-12-08)

- **File-access trace.** `strace` is not installed, so a Python audit hook (`sys.addaudithook`, `open` events) ran inside the API process for one `generate --dry-run` of SokoBeauty. Outside the standard library and installed packages the Engine process opened only three files: the Engine never reads project or pack files, because the client sends them in the request. The one file opened more than once was the bundled authoring manifest `dryv.typescript.yaml` (10 times); `builtin_author_manifest` is now cached.
- **Time to first file and peak memory.** Two runs against one Engine: the first artifact left the API 4.7 s into a 19.8 s run (validate 1.0 s, plan 2.3 s, render 18.8 s). In the second run the log reported 19.6 s to the first artifact in a 15.3 s run; I did not find why that figure exceeds the total, so treat it as unexplained. Peak resident memory of the Engine process was 1.31 GB after the first run and 1.48 GB after the second, higher than the 1.0 GB of the first baseline. That baseline came from a different harness, so the two are not directly comparable, and streaming does not by itself lower the peak because the Engine still holds every artifact until the end.
- **Sizes with stored evidence.** Applying a generation to a scratch clone of SokoBeauty stored a 192.8 MB receipt. The trace inside it is 107.0 MB as JSON; the slim `previous_trace` the CLI sends back is 77.5 MB (28% smaller, same change analysis). The completion event of that run was 99.0 million characters with the path table. The upload is still large because the slim form keeps every artifact's determinants and semantic references; shrinking it further means the Engine keeping state, which is left to the client by design.
- **Small examples** (validate and plan in process, best of 5): quickstart 1 ms and 3 ms, rpc-daemon 2 ms and 4 ms, pack-zod 3 ms and 7 ms, pack-nestjs 10 ms and 29 ms. Rendering needs the Template Servers and was not timed for them.

## Measuring again

Start the Engine with its Template Servers on ports that are free (`dryv-api serve --template-server <descriptor>`), send one `generation.start` over `/v1/generate` with the project as an in-memory workspace, and read the `[Generate] validate / plan / render / total` log lines. Restart the Engine between runs for cold numbers: a second run in the same process is faster (later requests find the Template Server connection and parsed documents warm). For hot spots, a sampler thread over `sys._current_frames()` and `cProfile` toggled by a signal were enough; no extra dependency is needed.
