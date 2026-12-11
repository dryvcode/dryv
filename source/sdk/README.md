# Repository tooling

Internal commands, checks and their tests; this is not a published SDK. Read the [tooling guide](../../docs/contributing/development/tooling.md) for commands and behavior.

- `commands/`: development, component dispatch, checks, examples and release tagging.
- `checks/`: docs, imports, packaging, types, packs and applications.
- `tests/commands/` and `tests/checks/`: behavior and failure handling for their respective tooling.
- `tests/integration/`: complete journeys; their immutable projects live in `tests/fixtures/projects/` and are excluded from ordinary SDK test discovery.

The root `scripts/` directory contains only four thin POSIX launchers. Extend existing tooling before adding an entrypoint; keep code typed and tests useful. Run `bun run test:orchestration` and the owning checks after changes. Documentation uses one AST checker at `checks/docs.ts`, called by `bun run check:docs` and the aggregate checks.

`commands/launch.mjs` is their shared bootstrap: plain JavaScript detects supported
runtimes before executing TypeScript. Setup and the starter CLI honor explicit,
cached and available runtime choices; contributor commands check for Bun. Successful
setup preferences live under ignored `.dryv/setup.json` and never skip builds or
installation. Python setup uses available uv or venv + pip, with explicit overrides.

`commands/orchestrate.ts setup` also runs directly under Node >=22.18.0, Bun >=1.4.2 or Deno >=2.5.6. It accepts `--runtime`, `--python-manager`, `--python`, `--venv` and `--template-port-base` for generation setup. Contributor checks retain their Bun/uv toolchain. See [runtime setup](../../docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup) and the full workflow proof in `tests/integration/runtime-compat.ts`.
