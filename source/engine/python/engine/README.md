# Dryv Engine

Canonical Runtime IR, validation, deterministic planning, context projection and generation coordination. The native import is `dryv.engine`. It receives virtual workspace data and never gains host filesystem or process authority.

From the repository root run `bun run source engine test`. See the [implementation reference](../../../../docs/documentation/reference/engine/implementation.md), [IR](../../../../docs/documentation/reference/ir/README.md) and [architecture](../../../../docs/documentation/concepts/architecture/overview.md).

Production backends must satisfy the execution and security requirements of
their selected operations. Expression policies require policy decision support.
A dispatch-only RPC selection cannot supply persistence, retry or timeout behavior.
Planning reports an unmet requirement before rendering.
