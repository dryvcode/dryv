---
{
  id: DOC-GUIDE-CONCEPTS-ENGINE,
  name: "Engine behaviour",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code: [source/engine/python/engine/src/dryv/engine/modules],
    },
}
---

# Engine behaviour

The Engine coordinates meaning and generation. It works on explicit data (a virtual workspace, IR, usage, packs and template resources) and returns plans, artifacts and traces. It behaves identically whether it's embedded as a library or called through the API.

## Stages

```text
load ─▶ validate ─▶ resolve/index ─▶ load usage + packs ─▶ select ─▶ plan artifacts
     ─▶ analyse templates ─▶ project context ─▶ render (via RendererPort) ─▶ artifacts + trace
```

These are responsibilities, not a required module layout. The current modules are `modules/semantic/{loading,validation,serialization}` and `modules/generation/{packs,planning,templates,context,rendering}`.

## Rules

- **Validation gates everything.** Planning never runs on semantically invalid IR. Pack and usage validation are separate from semantic validation.
- **Plan before rendering.** File identities, paths, symbols, dependencies and collisions are all known before any template runs. See [artifact graph](../../reference/general/artifact-graph.md).
- **Demand-driven context.** Templates get only the context paths they were analysed to read, never a live object graph or engine callbacks. See [context resolution](../../reference/general/context-resolution.md).
- **Narrow rendering.** A render request is template closure + context + configuration. A renderer never needs to understand Dryv concepts.
- **Deterministic concurrency.** Independent renders can run concurrently with bounded queues and backpressure. Completion timing never changes artifact identity, order or content.
- **Cache correctness beats speed.** A cache key includes everything that affected the result: context, template closure, renderer fingerprint and output-affecting options. A failed or cancelled build is never cached as success.
- **Staged diagnostics.** Failures are reported against the stage that caused them (load, validation, reference, pack, selection, context, collision, renderer) with stable codes and provenance.
- **Two-way explainability.** Dryv can answer both "why does this file exist?" and "what does this concept generate?" See [tracing](../../reference/general/tracing.md).
- **Limited machine authority.** The Engine never reads host paths, installs packages, runs processes or writes the workspace. It _requests_ environment facts, and a Client performs them.

## Capabilities

The built-in Engine advertises `prepare`, `validate`, `plan`, and `generate` (only when a RendererPort is configured). It never advertises an operation it can't perform in the current composition.
