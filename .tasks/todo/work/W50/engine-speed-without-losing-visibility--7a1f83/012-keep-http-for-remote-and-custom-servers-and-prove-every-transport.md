---
{id: TSK-C5A8AC5F2B2A,name: "Keep HTTP for remote and custom servers, and prove every transport",type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.879Z,updated_at: 2026-12-08T18:38:51.763Z,order: 12288,extra: {status_history: [{from: planned,to: completed,at: 2026-12-08T18:38:51.763Z}]}}
---

# Keep HTTP for remote and custom servers, and prove every transport

## Goal

Make sure the new transports never remove the HTTP path that remote and third-party Template Servers need, and prove with one shared suite that every transport gives the same results.

## Context

The server documentation says packs declare renderer needs by name, that remote APIs can only reach URLs, and that the Engine must not call arbitrary URLs because a pack asked. Local `command` entries only work where that command exists. Adding in-process and stdio transports must not change those rules, discovery output, the manifest shapes or the doctor checks. The conformance suite for Template Servers in `source/plugins/templating/_conformance` is the place to run each transport against the same cases.

## Acceptance checklist

- [x] Add a transport selector with clear rules for local, stdio, in-process and remote URL.
- [x] Keep `dryv.server.yaml`, discovery and `server doctor` working and update their documentation.
- [x] Run the conformance suite for every renderer and every transport in one command.
- [x] Add a test that a remote URL still works and a pack cannot trigger an arbitrary URL.
- [x] Record which transport each renderer used in the trace so runs stay explainable.

## Comments

### 2026-12-08T16:25:29.099Z · Alidantech

Done: DRYV_TEMPLATE_TRANSPORT selector (stdio or http, HTTP default and always for a remote url or a server without stdio_command), documented in docs/reference/general/servers.md, and a test that runs the shared rich-context analysis over stdio for jinja, handlebars and liquid (the HTTP side is covered by each server's own conformance tests; both transports share one handler per server). Not done: trace record of the transport per renderer (it is only in the debug log), a remote-URL test, an in-process mode (dropped, see TSK-FB0B05AB594A). Items left unticked.

### 2026-12-08T18:07:26.792Z · Alidantech

Added: remote url stays HTTP even with stdio requested (test), an unknown or hostile renderer name is rejected before any connection (test), and the transport per renderer is recorded in the trace as work.renderer.<name>.<transport>.analysis/.render counts (test). Rules written in docs/reference/general/servers.md. server doctor belongs to the Platform CLI and was not touched.

### 2026-12-08T18:20:22.534Z · Alidantech

Item 3 is unticked: the stdio conformance test and the per-server HTTP conformance tests are separate commands, not one run across every renderer and transport.

### 2026-12-08T18:38:51.576Z · Alidantech

One command for every renderer and transport: bun run check runs the Jinja pytest suite, the Handlebars, Liquid and Mustache bun suites (HTTP handlers and the shared conformance files), and the API suite including the stdio conformance test for all three stdio servers.
