---
{
  id: DOC-GUIDE-SYSTEMS-API,
  name: "API",
  type: documentation,
  extra:
    { status: stable, updated: 2026-09-25, code: [source/engine/python/api] },
}
---

# API

**Purpose:** process and network orchestration. It exposes Engine operations over transports and coordinates Clients, authored builds and Template Servers, without becoming a semantic model.

Package registry and knowledge/content routes are Platform services. Dryv clients discover and download public packs from Platform while local/Git packs and local Engine operation remain available independently. The Engine API retains the public pack descriptor contract but does not own namespace, publication, docs-index, or content persistence.

```text
Client ⇄ HTTP/WebSocket ⇄ API ⇄ EnginePort ⇄ Engine
                           └─ TemplateRendererAdapter ⇄ Template Server
```

## Owns

- HTTP and WebSocket routes, request parsing and response encoding, version discovery.
- Session and build correlation, and the Authoring Protocol stream bridge.
- Environment Protocol transport.
- Generation event streaming.
- Template Server discovery, connection, sessions and cleanup. `TemplateRendererAdapter` is part of the API, not a separate system.
- Operational logging: routes, status, duration, correlation, renderer lifecycle.

## Never

It never reinterprets IR, validates semantics independently, selects items, chooses templates or paths, renders, touches the caller's filesystem, or imports Author SDK declarations.

A path inside a virtual workspace is data, not permission to read that path on the API host.

## Routes

| Route                                                         | Purpose                                                    |
| ------------------------------------------------------------- | ---------------------------------------------------------- |
| `GET /`                                                       | Discovery: API URL, versions, connected `template_servers` |
| `GET`, `HEAD /health`                                         | Public health check for container and deployment probes    |
| `/v1/session`                                                 | Session lifecycle                                          |
| `/v1/prepare`, `/v1/validate`, `/v1/plan`, `/v1/generate`     | Engine operations on a virtual project                     |
| `/v1/authoring/{session_id}/{build_id}`                       | Authoring stream ingestion                                 |
| `/v1/builds/{session_id}/{build_id}/{validate,plan,generate}` | Continue from a completed authored build                   |

## Operation

```bash
dryv-api serve            # --debug or DRYV_API_DEBUG=1 for verbose logs; --no-color / NO_COLOR
```

Logs never include request bodies, even in debug mode, because workspaces can contain secrets. Configured Template Servers are connected at startup, so connectivity failures surface before generation begins.

## Commands

```bash
cd source/engine/python/api
uv sync && uv run ruff format . && uv run ruff check --fix . && uv run mypy && uv run pytest
```
