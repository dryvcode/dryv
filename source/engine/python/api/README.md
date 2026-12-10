# Dryv API

HTTP/WebSocket transport, authoring sessions and renderer coordination around the Engine. Native import: `dryv.api`. No account, database, Engine key or Platform client is required.

Run `bun run dev` from the repository root for the API and all four source renderers; keep it on loopback. Run `bun run source api test` for the owning tests. See [API reference](../../../../docs/documentation/reference/engine/api.md), [observability](../../../../docs/documentation/guides/operations/observability.md), and [server configuration](../../../../docs/documentation/reference/engine/servers.md). The published Engine image bundles Jinja and Handlebars only.
