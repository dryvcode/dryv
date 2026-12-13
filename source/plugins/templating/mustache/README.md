# Dryv Mustache Template Server

Standalone TypeScript implementation of the Dryv Template Server Protocol using Mustache.js.

Read the [maintained documentation](../../../../docs/documentation/reference/templates/renderers/mustache.md) for configuration, usage, limits and verification.

Tests separate rendering behavior under `tests/rendering/` from server transport under `tests/server/`.

Portable checkout setup builds this server for Node, Bun or Deno and configures its launch command. See [runtime setup](../../../../docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup). Contributor tests still run with Bun.
