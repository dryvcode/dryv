---
{id: TSK-FB0B05AB594A,name: In-process transport for the Jinja renderer,type: task,status: archived,priority: medium,created_at: 2026-12-08T15:11:30.753Z,updated_at: 2026-12-08T16:25:08.296Z,order: 10240,extra: {status_history: [{from: planned,to: archived,at: 2026-12-08T16:25:08.296Z}]}}
---

# In-process transport for the Jinja renderer

## Goal

Let the Engine call the Jinja renderer directly in its own process, so a Python renderer needs no HTTP request, no serialization and no separate server for ordinary local runs.

## Context

Today every analysis and render request goes to a Template Server over HTTP, about 5432 render calls on the large project. The notes show the requests are small and keep-alive already helps, but Jinja still costs about 6.5 s of CPU across a run, and the transport adds work on both sides. The Engine already talks to renderers through a `RendererPort` interface, so a new implementation of that port can wrap the Jinja package directly. Template Servers must still only analyse and render their own syntax and must not decide paths or touch the workspace. The HTTP server stays for remote use.

## Acceptance checklist

- [ ] Implement a `RendererPort` that calls the Jinja package in process.
- [ ] Let the Engine choose in-process or HTTP by configuration, with in-process as the local default.
- [ ] Run the Jinja conformance suite against both transports with identical results.
- [ ] Keep the trace and progress events identical for either transport.
- [ ] Measure render time and memory, and update the server documentation.

## Comments

### 2026-12-08T16:25:02.799Z · Alidantech

Folded into the stdio transport task (TSK-9D98CE08FBD1), not built. An in-process Jinja renderer would run Jinja CPU inside the Engine process and serialise it with the Engine's own work, while today the two processes overlap. A persistent stdio subprocess keeps that overlap and also works for Jinja. dryv-jinja depends on dryv-api, so the API cannot import it anyway.
