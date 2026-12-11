# Repository tooling

This is internal tooling for developing and checking this repository. It is not a published SDK or part of the Engine's semantic implementation.

| Directory   | Purpose                                                                                |
| ----------- | -------------------------------------------------------------------------------------- |
| `commands/` | Development supervision, repository checks, component dispatch and release tagging     |
| `checks/`   | Documentation, imports, Python packaging/types, pack fixtures and example verification |
| `tests/`    | Tooling behavior and failure handling; the Core journey lives in `tests/integration/`  |

The root `scripts/` directory contains four POSIX shell launchers: `dev.sh`, `check.sh`, `source.sh`, and `release.sh`. They locate the checkout and forward arguments through the shared plain-JavaScript bootstrap in `commands/launch.mjs`. Version detection, cached selection and command dispatch live there, rather than in shell implementations. They also work when launched from another directory, including checkout paths containing spaces.

`sh scripts/check.sh setup` and `sh scripts/check.sh --entry cli <command>` select
an explicit, cached or available supported Node/Bun/Deno runtime. Successful setup
stores preferences under ignored `.dryv/setup.json`; runtime versions and tool
availability are checked again on later launches. `--runtime` on setup overrides
exported `DRYV_RUNTIME`, then the cache, then detection (Bun, Node, Deno).
Python setup uses available uv or venv + pip, with explicit flags taking precedence.
See [runtime setup](../../documentation/guides/operations/starter-cli.md#runtime-and-python-setup).

The contributor commands below retain Bun APIs, `bun:test` and uv-managed development
environments. Their launchers select supported Bun and diagnose an incompatible
explicit runtime; they do not claim Node/Deno compatibility for those commands.
The plain-JavaScript bootstrap is necessary to detect versions before asking a
runtime to parse the TypeScript tooling.

Use the package commands from the repository root:

```sh
bun run dev
bun run check
bun run source engine test
bun run check:docs
bun run check:imports
bun run typecheck:python
bun run check:python-packages
bun run test:orchestration
bun run check:examples
bun run example <todo|store> [run|install|generate|test|check|reset|why <path>] [--open] [--fix]
```

`commands/example.ts` (also `bun run example:todo` and `example:store`) runs `uv sync` and, when there is a `package.json`, `bun install` in `examples/<name>`, trusts and generates it with the starter CLI using this checkout's `dryv-py` and `dryv-ts`, builds `web/main.ts` into `_generated/static`, and starts `app.main:app` with Uvicorn on port 8001 (todo) or 8002 (store), or `PORT`. A project can only use packs inside its own folder, so when `dryv.yaml` names `.packs` the runner copies `examples/packs/{backend,web}` there and gives the CLI a throwaway git index that lists the (ignored) copy; the repository index is not touched. `reset` removes `_generated/`, `data/` and `.packs/`, and generating without `_generated/` overwrites the CLI's records of the deleted files. `why <path>` runs `dryvx why` for one generated file. An example needs `dryv.yaml`, `app/main.py` and a `pyproject.toml` that sets pytest's `pythonpath = ["."]`. Python contracts need `dryv-author` there as a path dependency. TypeScript contracts need a `package.json` with `"@dryvcode/author": "file:../../source/plugins/authoring/typescript/author"` and a `tsconfig.json` that includes them; the example is not a root workspace.

`install` only installs dependencies. Generation runs the packs' actions; a failing required action fails the command with the action's output above the error. `check` installs, checks the handwritten code in `app/`, `tests/`, `contracts/` and `web/` (Python with this checkout's Ruff; TypeScript, HTML and CSS with Prettier), generates, then runs Pyright and, when there is a `tsconfig.json`, `tsc`. `check --fix` applies Ruff and Prettier fixes to those folders first; it never rewrites `_generated/`.

`bun run release X.Y.Z` checks release prerequisites and previews tags; it does not run the test suite. Run the full checks before releasing. Adding `--push` creates and pushes publishing tags and requires a clean, current `main`.

Extend existing commands before adding new tools. Keep the launchers small, use named contracts for known structures, and keep tests here. Do not add duplicate runners, unused helpers, compatibility wrappers for moved files, or tests that only enforce directory counts. Moves must update callers, root resolution, package commands, documentation and CI together.

`checks/release-ref.ts` enforces publishing from `main` history. `checks/npm-packages.ts <author|compiler> <output-directory>` packs already-built TypeScript packages with Bun and verifies the exact tarballs in an isolated npm consumer. Publishing workflows use these checks without rebuilding the artifacts afterward.

`checks/cli.ts` resolves the starter CLI or `DRYV_CLI` override. `checks/packs.ts` runs pack fixtures and their checks. `checks/examples.ts [<name>...]` verifies each runnable example: no generated files tracked; two clean copies generate identical output; generating again changes nothing and the checkout's `_generated/` matches; strict Pyright and `tsc`; the example's tests; and a started application serving `/` and `/docs`. It installs and generates through `commands/example.ts`, and removes its temporary copies and processes. `bun run check:examples` runs both.

Pack checks create disposable fixture projects without committed lockfiles. Their
dependency actions and tests may create lockfiles, so the runner sets `UV_LOCKED=0`
for commands inside those temporary projects. Commands in the maintained checkout
retain the caller's lock policy, including CI's `UV_LOCKED=1`.

`bun run format` and `format:check` cover the handwritten code of examples and pack tests (Ruff for Python, Prettier for TypeScript, HTML and CSS). `bun run typecheck` runs `checks/examples.ts --types`: strict Pyright and `tsc --strict` over pack fixture contracts and each runnable example (generated first, because its code imports the output). Other pack fixture code is typechecked by `checks/packs.ts` after it generates. `_generated/` and `data/` are never checked as sources.

Run `bun run dev` in another terminal, then `bun run test:core-journey` for the longer author/build/generate integration test. It uses temporary workspaces and checks runtime behavior, scaffold preservation, explainability and managed-file conflicts. It requires a running API with connected renderers and installs the generated project's dependencies. It is separate from the fast tooling tests.

Project artwork lives in `assets/branding/`; the published Engine image recipe lives in `deploy/engine/`. The optional Compose stack and standalone renderer image recipes were removed. Local development still runs all four renderers from source with `bun run dev`.

Run source checks, example checks and the core journey sequentially: they share local service ports and source build output. `bun run check:all` serializes source and example checks while running the independently ported container checks in parallel. A failed source stage still allows the example stage to report its own result.

## Generation setup across runtimes

The existing orchestrator also exposes `setup` under Node, Bun and Deno. It builds the starter CLI and local JavaScript packages and installs Python runtime packages into a venv using pip or uv. Runtime and Python-manager selections are independent; contributor checks continue to use Bun and uv. See [runtime setup](../../documentation/guides/operations/starter-cli.md#runtime-and-python-setup) for versions, flags, ignored local settings and generation proofs.
