# Dryv Liquid Template Server

Standalone TypeScript implementation of the Dryv Template Server Protocol using LiquidJS.

Read the [maintained documentation](../../../../docs/documentation/reference/templates/renderers/liquid.md) for configuration, usage, limits and verification.

Tests separate rendering behavior under `tests/rendering/` from server transport under `tests/server/`. Stdio frames reject invalid byte counts, incorrect terminators and truncated input.

Portable checkout setup builds this server for Node, Bun or Deno and configures its launch command. See [runtime setup](../../../../docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup). Contributor tests still run with Bun.
