# Dryv Liquid Template Server

Standalone TypeScript/Bun implementation of the Dryv Template Server Protocol using LiquidJS.

Read the [maintained documentation](../../../../docs/documentation/reference/templates/renderers/liquid.md) for configuration, usage, limits and verification.

Tests separate rendering behavior under `tests/rendering/` from server transport under `tests/server/`. Stdio frames reject invalid byte counts, incorrect terminators and truncated input.
