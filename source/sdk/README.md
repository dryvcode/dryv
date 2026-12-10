# Repository tooling

This is internal tooling for developing and checking this repository. It is not a published SDK or part of the Engine's semantic implementation.

| Directory   | Purpose                                                                                |
| ----------- | -------------------------------------------------------------------------------------- |
| `commands/` | Development supervision, repository checks, component dispatch and release tagging     |
| `checks/`   | Documentation, imports, Python packaging/types, pack fixtures and example verification |
| `tests/`    | Tooling behavior and failure handling; the Core journey lives in `tests/integration/`  |

The root `scripts/` directory contains exactly four POSIX shell launchers: `dev.sh`, `check.sh`, `source.sh`, and `release.sh`. They locate the checkout, forward arguments and replace themselves with the Bun process. They also work when launched from another directory.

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
```

`bun run release X.Y.Z` checks release prerequisites and previews tags; it does not run the test suite. Run the full checks before releasing. Adding `--push` creates and pushes publishing tags and requires a clean, current `main`.

Extend existing commands before adding new tools. Keep the launchers small, use named contracts for known structures, and keep tests here. Do not add duplicate runners, unused helpers, compatibility wrappers for moved files, or tests that only enforce directory counts. Moves must update callers, root resolution, package commands, documentation and CI together.

`checks/release-ref.ts` enforces publishing from `main` history. `checks/npm-packages.ts <author|compiler> <output-directory>` packs already-built TypeScript packages with Bun and verifies the exact tarballs in an isolated npm consumer. Publishing workflows use these checks without rebuilding the artifacts afterward.

`checks/cli.ts` resolves the starter CLI or `DRYV_CLI` override. `checks/prepare-example.py` is the shared preparation code used by the two example projects. `checks/examples.ts` verifies author typing, compilation parity and optionally repeat generation; `checks/packs.ts` runs pack fixtures and their checks.

Run `bun run dev` in another terminal, then `bun run test:core-journey` for the longer author/build/generate integration test. It uses temporary workspaces and checks runtime behavior, scaffold preservation, explainability and managed-file conflicts. It requires a running API with connected renderers and installs the generated project's dependencies. It is separate from the fast tooling tests.

Project artwork lives in `assets/branding/`; the published Engine image recipe lives in `deploy/engine/`. The optional Compose stack and standalone renderer image recipes were removed. Local development still runs all four renderers from source with `bun run dev`.
