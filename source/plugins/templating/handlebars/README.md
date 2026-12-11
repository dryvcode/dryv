# Dryv Handlebars Template Server

`@dryvcode/handlebars` is a TypeScript implementation of the shared Dryv template-server protocol using Handlebars.

Read the [maintained documentation](../../../../docs/documentation/reference/templates/renderers/handlebars.md) for configuration, usage, limits and verification.

Tests separate rendering behavior under `tests/rendering/` from server transport under `tests/server/`. Stdio frames reject invalid byte counts, incorrect terminators and truncated input.

Portable checkout setup builds this server for Node, Bun or Deno and configures its launch command. See [runtime setup](../../../../docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup). Contributor tests still run with Bun.
