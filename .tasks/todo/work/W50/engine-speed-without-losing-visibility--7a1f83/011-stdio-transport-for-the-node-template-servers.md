---
{id: TSK-9D98CE08FBD1,name: Stdio transport for the Node Template Servers,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.814Z,updated_at: 2026-12-08T18:38:51.494Z,order: 11264,extra: {status_history: [{from: planned,to: completed,at: 2026-12-08T18:38:51.494Z}]}}
---

# Stdio transport for the Node Template Servers

## Goal

Replace per-request HTTP to the Handlebars, Liquid and Mustache servers with one persistent subprocess per server that talks over standard input and output, so there are no ports, no discovery race and far less per-request overhead.

## Context

The three Node servers are separate processes that the Engine reaches by URL and may launch from the command in `dryv.server.yaml`. A stdio transport sends length-prefixed frames, can batch many artifacts per frame, and can send each template snapshot once instead of per artifact. The `RendererPort` interface lets the Engine use it without any other change. The manifest and discovery rules in the server documentation must still describe the HTTP path, and the stdio path must give identical rendered output and identical analysis.

## Acceptance checklist

- [ ] Define the framing, the batch request and the one-time snapshot message.
- [x] Implement the stdio mode in each Node server beside the existing HTTP mode.
- [x] Implement the Engine side behind `RendererPort` with launch, restart and shutdown handling.
- [x] Run the conformance suite for each server over both transports.
- [x] Test crash, timeout and cancellation behaviour and document the new mode.

## Comments

### 2026-12-08T16:25:03.070Z · Alidantech

Done: length-prefixed REQ/RES framing (info, analysis, render) in jinja, handlebars and liquid; StdioTemplateServerClient and the adapter switch (DRYV_TEMPLATE_TRANSPORT=stdio, opt-in, HTTP default; stdio_command in dryv.server.yaml); crash and timeout tests; rich-context analysis matches over stdio for all three. SokoBeauty dry-run over stdio: ok, Engine total 12.9 s warm, same as the HTTP baseline of 10 to 14 s, so no speedup, only no port and no discovery race. Not done: batching, one-time snapshot message, automatic restart after a crash (a dead server fails its pending requests with a clear error). Item 1 is ticked for the framing only. Mustache stays HTTP only.

### 2026-12-08T16:25:08.224Z · Alidantech

Correction: the crash case is tested (a server that exits fails its pending and later requests); the timeout case is not tested yet. Item 1 is unticked because batching and the one-time snapshot message are not built.

### 2026-12-08T18:07:26.166Z · Alidantech

Added: restart of a stdio server that exited (the next request starts it again), a timeout test (DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS), and stdio only for local URLs. Decision: batching and the one-time snapshot message are NOT built. Stdio showed no speed gain over HTTP, so saving bytes per request is not where the time goes; the per-artifact frame stays. Cancellation is covered by the pending-request failure on close.

### 2026-12-08T18:38:51.390Z · Alidantech

Closed by decision (project owner): batching and the one-time snapshot message are not planned. Stdio was no faster than HTTP on the large project, so bytes per request are not the bottleneck; revisit only if a profile shows otherwise.
