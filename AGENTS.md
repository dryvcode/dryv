# Agent rules for Dryv

These rules apply to every AI agent working in this repository, and they are a good summary for human contributors too. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Detailed guides are in [`docs/agents/`](docs/agents/), and the full documentation index is [`docs/README.md`](docs/README.md).

This repository is the open source part of Dryv (Apache-2.0): the engine, the API, the authoring SDKs and compilers, the template servers, schemas, packs and examples. The Platform `dryv` CLI, editor extensions and hosted services are distributed separately (see [DISTRIBUTION.md](docs/reference/distribution.md)). Code here must not call, require or assume any of them. The one CLI in this repository is the starter CLI in `source/cli` (run with `bun run dryvx <command>`, never published): it talks only to the Engine and must stay free of Platform login, Platform API calls and Engine keys or tokens.

## Workflow

- Keep `scripts/` limited to `dev.sh`, `check.sh`, `source.sh`, and `release.sh`. They only locate the repository and launch a command. Put tooling implementation in `source/sdk/commands/`, checks in `source/sdk/checks/`, and tests in `source/sdk/tests/`; read `source/sdk/README.md` first.
- Keep artwork in `assets/branding/` and the published Engine deployment in `deploy/engine/`. Do not recreate the removed top-level `sdk/`, duplicate dev runner, optional Compose stack, or standalone renderer image recipes without an explicit request.
- Keep tooling focused: extend an existing command before adding a new entry point. Do not add unused helpers, duplicate checks, speculative abstractions, boilerplate documentation, or tests that merely freeze folder counts. Tests should verify useful behavior and failure handling. Update callers and docs when moving or removing a tool.
- The repository has two long-lived branches: `develop` for all work, and `main`, the only branch that publishes. `develop` is merged into `main` through a pull request. Nothing goes to `main` before `develop`.
- Outside contributors work on a topic branch off `develop` (`feat/...`, `fix/...`, `docs/...`) and open a pull request into `develop`. Do not push to `main`, and do not merge, unless a maintainer asks.
- Decide which system owns a behaviour before you edit: Client, API, Engine, Author, Compiler, or Template Server.
- Read the package's README and tests before changing it.
- Keep changes small and focused. Update the docs and tests in the same change.
- Before you finish, run what applies: `bun run check` (everything that works without a CLI), or the package's own checks (`bun run source <component> test`). Run `bun run check:docs` after editing docs.
- Commit messages follow `type(scope): subject` and end with a `Signed-off-by:` line (`git commit -s`, [DCO](.github/DCO)). See [CONTRIBUTING.md](CONTRIBUTING.md).

## CI

- GitHub Actions run only for `main`: pushes to `main` and pull requests into `main`.
- Never edit `.github/workflows/` to run on `develop` or any other branch. Keep `branches: [main]` on every `push` and `pull_request` trigger.
- Don't expect CI results on `develop`. Checks run when `develop` is merged into `main`; run `bun run check` locally before you open a pull request.
- `.github/workflows/ci.yml` runs only what works from this repository alone: no hosted service. Checks that drive a `dryv` CLI (`source/sdk/checks/packs.ts`, `source/sdk/checks/examples.ts --verify-generated`, `bun run test:core-journey`) use the starter CLI in `source/cli`; set `DRYV_CLI` to use another.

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

<!-- BEGIN TASK MANAGED TASK-TOOL -->

## Task workspace

This project manages its work with Task (`taskcode`; `task` and `tc` are aliases). Task records, documents, decisions and handoffs live in `.tasks/` as Markdown files with YAML frontmatter. Read `.tasks/README.md` for how the tool works.

- **Write detailed tasks.** Task rejects scaffold-only or thin files: one task file per piece of work, with a Goal, Context and an Acceptance checklist of at least a few `- [ ]` steps ("task create --body-file"). Groups need detailed `goal.md` and `plan.md`. Read `.tasks/rules/task-writing.md` before creating work, and update the same file in follow-ups.
- Discuss and organise work on the task itself: `task comment <id> --text "…"` (authors come from `TASK_AUTHOR`, `identity.name` in `task.yaml` or git), `task move <id> --before|--after <id>` to reorder, `task update <id> --parent … --link blocks:TSK-… --add-watcher name --estimate 3 --repeat week`, `task attach <id> <file|url>` (files up to 1 MB, links for anything larger), `task template create|list` and `task create --template <id>`.
- Tick checkboxes with `task check <id> --item N | --section "Heading" | --all` instead of hand-editing.
- Create and change tasks through the CLI (`task create`, `task update <id> --status in-progress`) rather than keeping a separate TODO list. Do not hand-edit `id`, `status_history` or other managed frontmatter.
- Use `--json` for machine-readable output; commands exit non-zero on failure, and outside an interactive terminal they require explicit arguments instead of prompting.
- Moving a task to `in-progress` records the project's file changes automatically (with or without Git); `task changes <id>` shows what the task changed.
- Deleting is recoverable only briefly: `task delete <id> --yes` moves items to the OS temp folder; restore with `task undelete <trash-id>`. Prefer `task archive` for work that should be kept.
- Run `task validate` after editing anything inside `.tasks/`. Every Markdown file there needs valid frontmatter.
- Record meaningful decisions in `.tasks/decisions/` and agent handoffs in `.tasks/handoffs/`.

<!-- END TASK MANAGED TASK-TOOL -->
