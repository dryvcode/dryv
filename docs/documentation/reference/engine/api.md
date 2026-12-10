# Dryv API

The Dryv API is the client-facing process/network boundary for Dryv. It exposes Dryv operations and coordinates client environment capabilities while keeping Engine, renderer, provider-process, and filesystem details behind explicit contracts.

The API is **not** a second semantic model. Canonical software meaning remains owned by the Dryv Runtime/Engine.

This API serves Engine operations, not accounts, registry downloads or content publication. The included starter CLI uses local/Git pack resources and never calls Platform services.

## Public client surface

```text
GET    /
POST   /v1/prepare
POST   /v1/validate
POST   /v1/plan
WS     /v1/generate

WS     /v1/authoring/{sessionId}/{buildId}
DELETE /v1/authoring/{sessionId}/{buildId}

POST   /v1/builds/{sessionId}/{buildId}/validate
POST   /v1/builds/{sessionId}/{buildId}/plan
WS     /v1/builds/{sessionId}/{buildId}/generate
```

## No authentication

The Engine API needs no key or token anywhere. It runs locally on the user's machine (bound to `127.0.0.1` by default) or in an explicitly configured internal container; it must not be publicly exposed. There is no `Authorization` header, no WebSocket auth frame and no key configuration: each WebSocket route starts directly with its own protocol. Never expose an Engine to a public network. The Engine API has no database; Login is only needed for Platform features (sync, publishing, private packs), documented at https://docs.dryvcode.com. Browser CORS stays disabled by default.

Process-wide limits protect the Engine itself: at most two generations run at once and each times out after five minutes by default (`DRYV_API_CONCURRENT_GENERATIONS` / `--concurrent-generations`, `DRYV_API_GENERATION_TIMEOUT_SECONDS` / `--generation-timeout-seconds`). The request-size ceiling uses `DRYV_API_MAX_REQUEST_SIZE_MB`. `tests/server/test_generation_limits.py` covers keyless access, the concurrency limit and the generation timeout.

Because the Engine has no key, it refuses requests a web page could send to it. Only loopback `Host` values (`localhost`, `*.localhost`, `127.0.0.0/8`, `::1`) are served, which stops DNS rebinding; list any other host the Engine is reached by, such as the Playground's internal `engine` host, in `DRYV_API_ALLOWED_HOSTS` (comma or space separated). Requests without an `Origin` header (the CLI, the extension host, server-to-server calls) are allowed; a browser `Origin` must be a loopback page, an allowed host, or a local app shell (`vscode-webview:`, `vscode-file:`, `tauri:`). Anything else gets `421 host_not_allowed` or `403 origin_not_allowed`, on HTTP and WebSocket upgrades alike. `tests/server/test_request_origin.py` covers both checks.

The API uses Engine-owned contracts from `dryv.engine.contracts.engine`, `dryv.engine.contracts.engine.environment`, and the Runtime-owned authoring ingestion implementation. It does not define competing validation, planning, or Runtime IR semantics.

## Virtual project boundary

Clients provide project resources as a typed virtual workspace. A virtual path is data, not permission for the API or Engine to access a caller filesystem.

```text
EngineProject
├── entrypoint: dryv.yaml
└── workspace
    └── files
        ├── dryv.yaml
        ├── author.py
        ├── dryv.author.yaml  # current internal author-provider resource
        ├── packs/types/dryv.pack.yaml
        └── packs/types/templates/schema.j2
```

The client may gather project resources from a local filesystem, browser editor, archive, connected workspace, or another source. `dryv.author.yaml` is author-provider metadata, not a second semantic model. The current authoring preparation flow may carry it as a virtual workspace resource; the intended user-facing project configuration remains `dryv.yaml`, while provider manifests live with authoring implementations under `plugins/authoring/<language>/`. Transport code converts supplied resources into the canonical `VirtualWorkspace` contract.

The Engine starts at `entrypoint` and interprets Dryv relationships itself. The API does not parse pack semantics, select templates, or decide what authored declarations mean.

## Discovery

`GET /` returns:

- API protocol/version;
- the observed URL of the running API server;
- API orchestration capabilities;
- Engine operations;
- supported Dryv document versions;
- supported virtual workspace file kinds;
- supported Environment Protocol versions;
- supported Authoring Protocol versions;
- supported Runtime IR versions;
- the Template Servers currently connected by the API.

Each connected Template Server entry exposes operational discovery data only:

```text
kind
name
version
protocol_version
ready
url
websocket_url
session_url
capabilities
```

Local descriptor paths and process launch commands are intentionally not exposed to API clients.

The default runnable API eagerly connects its configured Jinja, Handlebars, Liquid and Mustache Template Servers during startup. Template Server configuration comes from server manifests; the source checkout uses `source/engine/python/api/dryv.server.yaml`. See [server wiring](servers.md). The published Engine image instead bundles Jinja and Handlebars. This makes the root discovery response describe real live connections rather than merely configured names, and makes connection failures visible before generation starts.

This lets a client reject incompatible compositions before doing work and inspect which renderer services are actually available.

## Prepare and Environment Protocol

`POST /v1/prepare` asks the Engine what the selected Dryv project requires from the caller environment.

For authored sources this can produce requirements such as:

```text
package.inspect
package.install
provider.ensure
resource.read
```

The client executes those machine-local operations only if it advertises the capability and, where required, the user approves the mutation. Results return as typed environment facts. The Engine consumes those facts and either asks for another requirement, blocks with diagnostics, or returns a ready `AuthoringExecutionPlan`.

The API coordinates this exchange; it does not install packages or infer language-specific execution rules itself.

## Authoring stream

Once preparation returns an authoring execution plan, the client launches the resolved compiler/provider and streams its Dryv Authoring Protocol JSONL frames to:

```text
WS /v1/authoring/{sessionId}/{buildId}
```

The API forwards bounded frames to Runtime-owned ingestion. Runtime validates:

- provider/protocol negotiation;
- Runtime IR version negotiation;
- session correlation;
- begin/batch/end ordering;
- batch sequence numbers;
- typed canonical record payloads;
- duplicate canonical identities;
- final item count;
- deterministic semantic SHA-256 digest;
- final canonical Runtime IR semantic validation.

Only after a valid explicit `end` barrier does the API report `authoring.completed`.

Completed authored builds are retained in a bounded in-process Runtime store until consumed or explicitly discarded. Clients can release an unused build with:

```text
DELETE /v1/authoring/{sessionId}/{buildId}
```

## Continuing an authored build

Runtime retains accepted IR for downstream authored-build operations. Explicit build exports and checkpoint capture may return accepted IR to the Client without transferring semantic authority.

For a completed build, the client calls the build-specific form of the normal Engine operation:

```text
POST /v1/builds/{sessionId}/{buildId}/validate
POST /v1/builds/{sessionId}/{buildId}/plan
WS   /v1/builds/{sessionId}/{buildId}/generate
```

The request still contains the original `EngineProject`. The API uses the build correlation only to retrieve the completed typed `DryvIR`, then asks the Engine-owned authoring materializer to create an equivalent in-memory project view:

```text
original dryv.yaml
source.type = author
        +
completed typed DryvIR
        ↓ Engine-owned materialization
virtual dryv.yaml
source.type = ir
source.path = .dryv/runtime/<build>.ir.json
        +
virtual canonical IR resource
        ↓
same Engine validate / plan / generate operation
```

This transformation never mutates the caller filesystem. It exists only for the downstream Engine operation.

The architectural rule is:

```text
CLI coordinates execution.
API correlates process/network state.
Runtime owns canonical IR and the author→IR continuation.
The same Engine operation owns validation, planning, and generation afterward.
```

There is no separate authored-generation engine and no API-owned semantic interpretation.

A completed build is consumed by a downstream operation. A client that wants a separate operation can perform another deterministic authoring build, which also avoids keeping canonical semantic state indefinitely in the API process.

## Validate

`POST /v1/validate` accepts the canonical `ValidateRequest` shape for an already Runtime-IR-backed project.

```json
{
  "contract_version": "dryv.engine/v1alpha1",
  "operation": "validate",
  "request_id": "validate-100",
  "project": {
    "entrypoint": "dryv.yaml",
    "workspace": {
      "files": [
        {
          "kind": "text",
          "path": "dryv.yaml",
          "content": "version: dryv/v1alpha1\nsources:\n  authoring:\n    ir: { type: ir, path: dryv.ir.yaml }\nauthoring:\n  source: { $ref: \"#/sources/authoring/ir\" }\ndestinations: {}\n"
        },
        {
          "kind": "text",
          "path": "dryv.ir.yaml",
          "content": "version: dryv.ir/v1alpha1\nkey: example\ninfo:\n  title: Example\n  version: v1\n"
        }
      ]
    }
  }
}
```

For authored projects the same request shape is sent to the build-specific validate route after authoring completes.

## Plan

`POST /v1/plan` returns `PlanResult`. Planned artifacts carry explicit pack/artifact identity, role, action, project-relative path, dependency paths, and trace references. Planning does not mutate a filesystem.

The build-specific plan route performs the same operation after Runtime materializes the completed authored IR.

## Generate

Limits and timeouts, set by environment variable or flag: `DRYV_API_GENERATION_TIMEOUT_SECONDS` (default 300), `DRYV_API_MAX_REQUEST_SIZE_MB` (default 64; the starter CLI's temporary Engine raises it), `DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS` (one analysis or render request, default 60) and `--projection-workers`.

Template context projection can run in worker processes for large generations (4000 or more planned artifacts). It is **off by default**: on a 5452-artifact project it saved about 4% of generation time for about 700 MB of memory. Opt in with `--projection-workers N`, `DRYV_ENGINE_PROJECTION_WORKERS` or `create_engine(projection_workers=N)` (`min(4, CPUs - 1)` is a sensible value; `0` or `1` keeps everything in the Engine process). If a worker fails the request falls back to in-process projection with a warning; output never changes. See [Engine performance notes](../../../design/archive/performance-notes.md).

Connect to `WS /v1/generate` or the build-specific generation route and send one `generation.start` message containing the canonical `GenerateRequest`.

`generation.completed` carries the trace once, as `evidence.trace`; the top-level `trace` is `null`. The same trace used to be repeated in both places (about 78 MB each for a 5000-artifact project). `generation.start` may carry `options: { "omit_completion_trace": false }` to get the older shape with the trace in both places. When a result has no `evidence`, `trace` stays. The starter CLI reads `evidence.trace`.

`generation.start` may also carry `options: { "path_table": true }`. Each distinct context path of a trace is then sent once, in a `paths` list at the end of the trace, and every artifact trace holds positions in it: `requestedPaths`, `materializedPaths`, `unmaterializedPaths` and `context[].path` become integers. A client expands them with `paths[index]` to get the plain trace back. Without the option the trace is unchanged. The starter CLI sets it; on the SokoBeauty project it takes the completion event from 127.7 to 99.0 million characters.

`generation.start` may carry `options: { "stream_artifacts": true }`. Without it the API sends every `artifact.started`, `artifact.chunk` and `artifact.completed` event only after the Engine has finished the whole run. With it each artifact's events go out as soon as the Engine completes that artifact (in plan order), while the remaining artifacts are still rendering, so a client can report or write files during generation. The events are the same ones in the same order for each artifact; `generation.diagnostic` events and the final `generation.completed` (or `generation.failed`, after any artifacts already sent) still come at the end. An engine that cannot report artifacts early falls back to the older behaviour. The starter CLI sets it.

A `generate` request may carry `previous_trace` so the Engine can explain what changed. Change analysis reads only each artifact's id, path, determinants and the semantic references of its context values, plus the trace's semantic records. A client may therefore send the previous trace without each artifact's `requestedPaths`, `materializedPaths` and `unmaterializedPaths`, and without context values that have no `semanticRefs`; the analysis is the same (tested in `test_change_analysis_slim_previous.py`). The starter CLI does this and keeps the complete evidence in its own state storage. The Engine keeps no history between requests: the client owns it (the starter CLI keeps it under its Dryv home), so the Engine can run detached, for example behind a daemon that several clients share, without per-user state. A client that wants the full trace of a run asks for it with `omit_completion_trace: false` and stores it itself.

The API streams typed events:

```text
generation.started
generation.diagnostic
artifact.started
artifact.chunk
artifact.completed
generation.completed
```

`artifact.started` declares the stable artifact `id` and whether the artifact is `text`, `binary`, or `delete`. The `id` is the Engine planner artifact identity; it matches `PlannedArtifact.id` and `GenerationTrace.artifacts[].artifact`. Text chunks use `encoding: "text"`. Binary chunks are base64 encoded only at the API transport boundary and use `encoding: "base64"`; the Engine contract itself keeps binary content as `bytes`.

The CLI decodes binary chunks before comparing or writing project output, so base64 transport data is never written as source bytes accidentally.

A failed Engine operation terminates semantically with `generation.failed`. The client decides whether returned artifacts are previewed, buffered, or applied.

## Internal boundary

```text
client / dryv CLI
  ↓ Environment + API protocols
Dryv API
  ↓ Engine-owned typed contracts
Engine / Runtime
  ↓
Canonical Runtime IR
  ↓
pack selection / planning / rendering
```

For authored input an additional process boundary exists before the canonical IR stage:

```text
project Author SDK code
  ↓ project language runtime
Author Compiler / Provider
  ↓ dryv.authoring/v1alpha1
API stream bridge
  ↓
Runtime authoring ingestion
  ↓
Canonical DryvIR
```

The API does not import author SDK declarations, compiler internals, template-language semantics, or caller filesystem APIs.

## Python embedding

Applications that already have an `EnginePort` implementation can host the API directly:

```python
from dryv.api.server import create_app

app = create_app(engine)
```

When the API itself owns a `TemplateRendererAdapter`, pass it explicitly so application startup/cleanup and root discovery track the live Template Server connections:

```python
app = create_app(engine, template_renderer=renderer)
```

## Runnable process

The package installs:

```text
dryv-api serve --engine-factory python.module:create_engine
```

The factory must return an object satisfying `EnginePort`.

The server defaults to `127.0.0.1:8750`; `--host` and `--port` can override that process binding. `--template-server` accepts a server manifest; repeat it to combine manifests. Startup output lists the API URL, discovery URL, and connected Template Server HTTP/WebSocket URLs.

## Typed boundary rule

Known API, Environment, Engine, Authoring, and Template Server discovery messages are typed contracts. Raw JSON exists only at transport/parser boundaries, where it is immediately validated or passed to the Runtime-owned protocol ingestor.

The client-facing API exposes Template Server operational identity and connection endpoints for discovery, but not renderer internals, local descriptor paths, launch commands, template-language semantics, or hidden project mutation behavior.
