---
{
  id: DOC-GUIDE-ARCHITECTURE,
  name: "Architecture",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-10-05,
      code:
        [
          source/engine/python/engine,
          source/engine/python/api,
          source/plugins,
          source/apps,
        ],
    },
}
---

# Architecture

This page is the single source for Dryv's tiers and repository layout. Other pages link here instead of repeating it.

## Three tiers, one authority

```text
Authoring  →  Canonical Runtime IR  →  Templating  →  Usage / generated output
```

| Tier           | Owns                                                                   | Document                                |
| -------------- | ---------------------------------------------------------------------- | --------------------------------------- |
| Authoring      | Declaring software meaning in a host language                          | author source → `dryv.ir.yaml`          |
| **Runtime IR** | **The only semantic authority**                                        | `dryv.ir/v1alpha1`                      |
| Templating     | How IR becomes files: selection, output placement, imports and exports | `dryv.pack.yaml` (`dryv.pack/v1alpha1`) |
| Usage          | Connecting IR and packs inside a real project                          | `dryv.yaml` (`dryv/v1alpha1`)           |

The Engine isn't a fourth tier. It's the runtime that validates IR, plans generation and coordinates rendering.

## Systems

Dryv is made of six systems. A new language or renderer adds an _implementation_ of a system, not a new system. See [systems](systems/README.md).

```text
Client ──▶ API ──▶ Engine ──▶ (RendererPort) ──▶ Template Server
  │                  ▲
  └─ launches ─▶ Compiler ◀── Author
```

| System          | Decides                                                      | Never does                                         |
| --------------- | ------------------------------------------------------------ | -------------------------------------------------- |
| Client          | Workspace I/O, processes, approvals, applying output         | Interpret meaning, select, plan                    |
| API             | Transport, sessions, streaming, renderer connections         | Reinterpret meaning, choose paths                  |
| Engine          | Validation, selection, planning, context, trace              | Touch the host filesystem, run processes, render   |
| Author          | Language-native declarations                                 | Generate code, choose packs or paths               |
| Compiler        | Translating authored definitions into the Authoring Protocol | Accept its own output as final                     |
| Template Server | Analysing and rendering one template syntax                  | Read IR, select, choose paths, touch the workspace |

> API coordinates. Engine decides. Client owns its environment. Template Server renders.

AI/tool protocols do not add another system. A future MCP server is a **Client implementation**: MCP is the caller-facing transport, while Dryv semantics and planning still come from API/Engine contracts.

## Generation pipeline

```text
author source ─▶ Compiler ─▶ Authoring Protocol ─▶ Runtime ingestion
                                                       │
serialized IR ─────────────────────────────────────────┤
                                                       ▼
                        load ─▶ validate ─▶ select (pack) ─▶ plan artifacts
                                                       │
            analyse templates ─▶ validate requirements ─▶ project context
                                                       │
                                  render ─▶ artifacts + trace ─▶ Client applies
```

Planning always happens before anything is written. The Engine returns artifacts as data, and the Client decides whether to write them.

## Three graphs

Generation keeps three graphs apart. Each one has a single owner.

| Graph                | Nodes and edges                                | Owner                                             | Built from                                            |
| -------------------- | ---------------------------------------------- | ------------------------------------------------- | ----------------------------------------------------- |
| Semantic graph       | IR declarations and their `$ref` relationships | Runtime IR                                        | Authoring or serialized IR                            |
| Artifact graph       | Planned files, symbols, imports and exports    | Planner                                           | Pack selections and templates over the semantic graph |
| Context request tree | The exact context paths one template reads     | Template Server analysis, validated by the Engine | Template source                                       |

The context **vocabulary** is static and typed ([reference/context](../reference/context/README.md)). Context **values** are demand-driven: the Engine projects only the paths a template's request tree asks for, then renders.

In one line each:

- Authoring defines software.
- Runtime IR owns canonical meaning.
- Packs define generation.
- The Planner builds the artifact structure.
- Template Servers analyse and render templates.
- The Engine owns Dryv context.
- Usage (`dryv.yaml`) connects the pieces.

## Repository layout

```text
apps/                            Client implementations
  cli/        TypeScript / Bun   dryv command
  vscode/     TypeScript         editor client
  site/       Next.js / Bun      website + public docs
engine/<language>/               backbone implementations
  python/engine/   uv            Runtime (import: dryv)
  python/api/      uv            API     (import: dryv.api)
  rust/                          reserved, empty
plugins/
  authoring/<language>/          author/ + compiler/ + dryv.author.yaml
    python/ (uv)  typescript/ (Bun)
  templating/<renderer>/         Template Servers
    jinja/ (uv)  handlebars/  liquid/  mustache/ (Bun)
schemas/                         JSON Schemas for editor validation
sdk/_examples/                       ir/, packs/, projects/
docs/                           these docs
```

Repository paths aren't package namespaces. Python imports stay `dryv` and `dryv.api` wherever the code lives.

## Documents and versions

| File               | Version string            | Owner                                          |
| ------------------ | ------------------------- | ---------------------------------------------- |
| `dryv.ir.yaml`     | `dryv.ir/v1alpha1`        | Runtime                                        |
| `dryv.pack.yaml`   | `dryv.pack/v1alpha1`      | Pack author                                    |
| `dryv.yaml`        | `dryv/v1alpha1`           | Project                                        |
| `dryv.author.yaml` | `manifestVersion: 1`      | Authoring implementation, not the user project |
| Authoring Protocol | `dryv.authoring/v1alpha1` | Compiler ↔ Runtime                             |
| Template protocol  | `dryv.templates/v1alpha1` | Engine ↔ Template Server                       |
| Trace              | `dryv.trace/v1alpha1`     | Engine                                         |

All contracts evolve in place at `v1alpha1` until a version bump is explicitly approved ([decision 0003](../reference/decisions/0003-evolve-v1alpha1-in-place.md)).
