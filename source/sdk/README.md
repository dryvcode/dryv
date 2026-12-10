# Repository tooling

Internal commands, checks and their tests; this is not a published SDK. Read the [tooling guide](../../docs/contributing/development/tooling.md) for commands and behavior.

- `commands/`: development, component dispatch, checks, examples and release tagging.
- `checks/`: docs, imports, packaging, types, packs and applications.
- `tests/`: behavior and failure handling; longer integration proofs live in `tests/integration/`.

The root `scripts/` directory contains only four thin POSIX launchers. Extend existing tooling before adding an entrypoint; keep code typed and tests useful. Run `bun run test:orchestration` and the owning checks after changes. Documentation uses one AST checker at `checks/docs.ts`, called by `bun run check:docs` and the aggregate checks.
