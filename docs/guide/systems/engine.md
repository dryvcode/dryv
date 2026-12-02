---
{
  id: DOC-GUIDE-SYSTEMS-ENGINE,
  name: "Engine",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code: [source/engine/python/engine],
    },
}
---

# Engine

**Purpose:** the semantic Runtime. It owns Runtime IR meaning and turns validated IR, usage and packs into explicit plans and generated artifacts.

```text
API ─(typed contracts)─▶ Engine ─(RendererPort)─▶ renderer supplied by composition
```

## Owns

- Canonical contracts and Runtime IR: loading, validation, serialization, digests.
- Environment requirement planning (`prepare`).
- Authoring ingestion, and materialising a completed build into an IR-backed project view.
- Usage interpretation, pack loading, selection, artifact planning, collision detection.
- Template analysis validation, demand-driven context projection, render request construction.
- Artifact identity, paths, dependencies, trace and diagnostics.

## Never

It never reads arbitrary host paths, installs packages, runs processes, uses Git credentials, writes the workspace, implements HTTP/WebSocket, embeds a renderer, or defines author-language syntax.

## Properties

- Stateless where possible. Completed authored builds live in bounded, lifecycle-managed storage.
- Deterministic. Equivalent inputs produce equivalent plans, artifacts and traces, regardless of traversal or transport timing.
- Typed diagnostics for every stage. It never partially mutates a workspace, because it can't.

## Capabilities

`prepare`, `validate`, `plan`, `generate` (the last only when a RendererPort is configured).

## Commands

```bash
cd source/engine/python/engine
uv sync && uv run ruff format . && uv run ruff check --fix . && uv run mypy && uv run pytest
```

Behaviour: [concepts/engine](../concepts/engine.md). Contracts: [reference](../../reference/README.md).
