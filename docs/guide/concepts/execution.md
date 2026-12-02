---
{
  id: DOC-GUIDE-CONCEPTS-EXECUTION,
  name: "Execution model",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code:
        [
          source/apps/cli/src,
          source/engine/python/api/src/dryv_api,
          source/plugins/authoring/python/dryv.author.yaml,
        ],
    },
}
---

# Execution model

Dryv is polyglot inside (Bun CLI, Python Engine/API, Python/TypeScript compilers, Python/Bun renderers), but it should feel like one tool with one `dryv` command.

## Roles and protocols

| Role                  | Talks through                                | Transport today                    |
| --------------------- | -------------------------------------------- | ---------------------------------- |
| Client (CLI, VS Code) | Environment Protocol → API                   | HTTP / WebSocket                   |
| API + Engine          | EnginePort (in-process)                      | Python calls                       |
| Compiler              | Authoring Protocol `dryv.authoring/v1alpha1` | stdio JSONL, bridged by the Client |
| Template Server       | Template protocol `dryv.templates/v1alpha1`  | HTTP (`/analysis`, `/render`)      |

Protocols define the boundaries. Transports can change without changing meaning.

## Authored build flow

```text
Client ─ POST /v1/prepare ─▶ Engine reads dryv.yaml, resolves sources.authoring.*.type
       ◀─ environment requirements (package.inspect, package.install, provider.ensure)
Client runs generic environment operations (with approval)
Client launches compiler ─ stdio JSONL ─▶ provider-hello, begin, batch…, end
Client streams frames ─▶ /v1/authoring/{session_id}/{build_id}
Runtime ingestion validates order, counts, digest and final IR  ── completion barrier
Client ─ /v1/builds/{session_id}/{build_id}/{validate|plan|generate}
Runtime builds an in-memory IR-backed project view ─▶ the normal Engine path
```

Rules:

- **The Client stays generic.** It runs typed environment operations. It never branches on "if Python" or "if TypeScript".
- **IR never goes back to the Client.** Runtime keeps the completed `DryvIR` under `(session_id, build_id)` and continues from there. Nothing is written to `.dryv/runtime/` in the project.
- **No partial builds.** The `end` frame is a completion barrier. Downstream operations never start from a partially accepted document.
- **Bounded retention.** A completed build is either consumed or explicitly discarded.

## Authoring implementation manifest

Each authoring implementation ships a `dryv.author.yaml`, for example `source/plugins/authoring/python/dryv.author.yaml`. The Engine bundles these manifests and resolves the authored source `type` from `dryv.yaml` (`python`, `typescript`) to one of them. Projects never copy a manifest, and an unknown authoring source type fails during Usage validation. A test keeps each bundled copy identical to its implementation's file. The manifest names the author package, the compiler executable and its author-version compatibility, the protocol and IR versions, and how the project runtime is discovered. It's operational metadata, not meaning.

The project SDK (`uv add dryv-author`, `bun add @dryvcode/author`) is owned by the project's package manager. Dryv owns the compiler executables.

## CLI commands today

`init`, `validate`, `build`, `plan`, `generate`, `doctor`, `watch`, `info`, `capabilities`, and artifact workflows such as `pack validate`, `author test`, `template-server doctor`, and `server validate`.
