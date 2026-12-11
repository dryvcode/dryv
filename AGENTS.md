# Agent rules for Dryv

These rules apply to every AI agent working in this repository, and they are a good summary for human contributors too. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Detailed guides are in [`docs/contributing/`](docs/contributing/README.md), and the full documentation index is [`docs/README.md`](docs/README.md).

This repository is the open source part of Dryv (Apache-2.0): the engine, the API, the authoring SDKs and compilers, the template servers, schemas, packs and examples. The Platform `dryv` CLI, editor extensions and hosted services are distributed separately (see [DISTRIBUTION.md](docs/documentation/reference/distribution.md)). Code here must not call, require or assume any of them. The one CLI in this repository is the starter CLI in `source/cli` (run with `bun run dryvx <command>`, never published): it talks only to the Engine and must stay free of Platform login, Platform API calls and Engine keys or tokens.

## Workflow

- Generation setup and the starter CLI support Node, Bun and Deno; use `sh scripts/check.sh setup` and `sh scripts/check.sh --entry cli <command>` on POSIX for detected/cached choices. Explicit setup flags override detection; see the [runtime setup guide](docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup). Contributor checks below still use Bun APIs, `bun:test` and uv environments; do not infer generation's tool requirements from those checks.

- Keep `scripts/` limited to `dev.sh`, `check.sh`, `source.sh`, and `release.sh`. They only locate the repository and launch a command. Put tooling implementation in `source/sdk/commands/`, checks in `source/sdk/checks/`, and tests in `source/sdk/tests/`; read `source/sdk/README.md` first.
- Keep artwork in `assets/branding/` and the published Engine deployment in `deploy/engine/`. Do not recreate the removed top-level `sdk/`, duplicate dev runner, optional Compose stack, or standalone renderer image recipes without an explicit request.
- Keep tooling focused: extend an existing command before adding a new entry point. Do not add unused helpers, duplicate checks, speculative abstractions, boilerplate documentation, or tests that merely freeze folder counts. Tests should verify useful behavior and failure handling. Update callers and docs when moving or removing a tool.
- The repository has two long-lived branches: `develop` for all work, and `main`, the only branch that publishes. `develop` is merged into `main` through a pull request. Nothing goes to `main` before `develop`.
- Outside contributors work on a topic branch off `develop` (`feat/<topic>`, `fix/<topic>`, `docs/<topic>`) and open a pull request into `develop`. Do not push to `main`, and do not merge, unless a maintainer asks.
- Decide which system owns a behaviour before you edit: Client, API, Engine, Author, Compiler, or Template Server.
- Read the package's README and tests before changing it.
- Place tests under their owning package, grouped by behavior. Use short subject filenames within domain folders; keep complete workflows in integration suites. Reuse focused typed fixtures, keep file inputs in `tests/fixtures/`, and give temporary resources guaranteed teardown. Preserve discovered cases and assertions when moving tests; update all runners and references. See the [testing guide](docs/contributing/development/testing.md).
- Keep changes small and focused. Update the docs and tests in the same change.
- Before you finish, run what applies: `bun run check` (everything that works without a CLI), or the package's own checks (`bun run source <component> test`). Run `bun run check:docs` after editing docs.
- Commit messages follow `type(scope): subject` and end with a `Signed-off-by:` line (`git commit -s`, [DCO](.github/DCO)). See [CONTRIBUTING.md](CONTRIBUTING.md).

## CI

- GitHub Actions run only for `main`: pushes to `main` and pull requests into `main`.
- Never edit `.github/workflows/` to run on `develop` or any other branch. Keep `branches: [main]` on every `push` and `pull_request` trigger.
- Don't expect CI results on `develop`. Checks run when `develop` is merged into `main`; run `bun run check` locally before you open a pull request.
- `.github/workflows/ci.yml` runs only what works from this repository alone: no hosted service. Checks that drive a `dryv` CLI (`source/sdk/checks/packs.ts`, `source/sdk/checks/examples.ts`, `bun run test:core-journey`) use the starter CLI in `source/cli`; set `DRYV_CLI` to use another.

## Architecture invariants

- Canonical Runtime IR is the only semantic authority. Authoring compiles to it. Packs and Template Servers consume projections of it.
- Authoring never generates source, selects packs, or decides output paths.
- Template Servers only analyse and render their own syntax. They don't decide paths or touch the workspace.
- Clients own filesystem and environment interaction, never semantics.
- Generation is deterministic and explainable. No hidden conventions.

## Contracts

- Known structures use named, typed contracts. No `dict[str, Any]`, `dict[str, object]`, or `Record<string, unknown>` past the parsing boundary.
- The version family is `v1alpha1`, evolved in place. Do not add `v1alpha2`, `v1beta1`, `v2`, aliases, or migration layers unless that has been explicitly approved.
- Do not propose parallel or replacement contract families, compatibility aliases or contract-version migration layers. Extend the existing `v1alpha1` contracts in place. Database schema and data migrations in generated applications are a feature, not contract versioning.
- Repository paths are not package namespaces. Python product imports use the native namespace packages `dryv.engine`, `dryv.api`, `dryv.author`, `dryv.compiler`, and `dryv.templating.jinja`. No distribution owns a shared `dryv/__init__.py` or `dryv/templating/__init__.py`.
- **Hard import rule:** same-directory imports (`./module`, `.module`) are allowed. Parent-relative imports (`../`, `../../`, `..module`, `...module`) are forbidden in maintained code, tests, fixtures and emitted templates. Use a package namespace or configured root alias (`dryv...`, `dryv.api...`, `#/...`, `@/...`, `#root/...`) instead. Preserve runtime resolution when converting imports.
- Run `bun run check:imports` and `bun run typecheck:python` after Python/import changes. The latter runs mypy and Pyright with each package's own virtual environment, so command-line checks catch Pylance-style call errors. Fix diagnostics without disabling their rules.
- Pydantic wire aliases must use `validation_alias` and `serialization_alias` when code constructs models by Python field name. Keep both wire aliases and `validate_by_name` enabled so editor and runtime constructor contracts agree.

## Approval and documentation

- This approved task authorizes its specified changes. Before future edits, state the outcome and affected behavior, examples and evidence. Ask before widening scope, removing capabilities, changing contracts beyond authorization or weakening/deleting regression evidence. Never hide a regression by removing its documentation or changing expected output merely to pass.
- Update relevant tests, maintained examples and docs with behavior, contract, diagnostic, generated-output or dependency changes. Explain when an internal refactor has no reader-visible docs impact. Preserve user changes and recheck HEAD/worktree before each batch.
- Follow [shared coding rules](docs/contributing/development/coding.md), [documentation maintenance](docs/contributing/documentation/maintenance.md), and [scoped example rules](examples/AGENTS.md). Read the owning package README and tests before edits.
- Keep component documentation in README entrypoints; detailed guidance lives in `docs/`. Root/GitHub files and scoped AGENTS files are exceptions. Task records and prototypes are optional local work under ignored `.docs/`; never require their CLI, files or attachments to build or contribute.
