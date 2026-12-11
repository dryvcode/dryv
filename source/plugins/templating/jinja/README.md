# Dryv Jinja Plugin

The Jinja plugin is the first runnable implementation of Dryv's shared template-server contract.

Read the [maintained documentation](../../../../docs/documentation/reference/templates/renderers/jinja.md) for configuration, usage, limits and verification.

Tests separate rendering behavior under `tests/rendering/` from server transport under `tests/server/`. Stdio frames reject invalid byte counts, incorrect terminators and truncated input.
