---
{
  id: DOC-GUIDE-SYSTEMS-TEMPLATE-SERVER,
  name: "Template Server",
  type: documentation,
  extra:
    { status: stable, updated: 2026-09-25, code: [source/plugins/templating] },
}
---

# Template Server

**Purpose:** renderer providers. A Template Server parses its own template language, reports which context paths a template reads, and renders an immutable snapshot with explicit context. It's semantically dumb.

```text
Engine ─(RendererPort)─▶ API adapter ─ dryv.templates/v1alpha1 ─▶ Template Server
   POST /analysis  → context requirements
   POST /render    → rendered content + diagnostics
```

## Owns

- Discovery metadata: kind, version, protocol, capabilities, extensions.
- Parsing and analysing its syntax: aliases, loops, includes and partials, bounded dynamic access.
- Strict rendering of snapshots: a missing value is a failure, never an empty string.
- Renderer diagnostics.

## Never

It never interprets Runtime IR, knows what a Schema means, selects items, chooses templates or paths, touches the Client filesystem, or loads arbitrary helper or extension code.

> Engine selects and plans. Template Server renders. Client applies.

## Hermeticity

A server receives only the template closure, the context, the built-in versioned helper/filter set and its configuration. Jinja uses a sandbox with a supplied-resource loader. Handlebars disables prototype access. Liquid uses supplied templates with strict filters. These are application-level constraints, not OS sandboxing.

## Implementations

| Renderer   | Location                               | Stack           | Analysis                                            |
| ---------- | -------------------------------------- | --------------- | --------------------------------------------------- |
| Jinja      | `source/plugins/templating/jinja`      | Python, uv      | yes                                                 |
| Handlebars | `source/plugins/templating/handlebars` | TypeScript, Bun | yes                                                 |
| Liquid     | `source/plugins/templating/liquid`     | TypeScript, Bun | yes                                                 |
| Mustache   | `source/plugins/templating/mustache`   | TypeScript, Bun | **no**, so it can't be used for analysed generation |

An older session transport (`template.put`, `render.file`, streamed chunks) remains for direct plugin clients. It isn't the Engine's generation port.

## Commands

```bash
cd source/plugins/templating/jinja      && uv sync && uv run ruff check . && uv run mypy && uv run pytest
cd source/plugins/templating/handlebars && bun install && bun run typecheck && bun test && bun run build
```

Protocol: [spec/template-context](../../reference/general/template-context.md).
