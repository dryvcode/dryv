# Contributing to Dryv

Start with the [documentation index](docs/README.md) and the [contributor guide](docs/contributing/README.md). Contributions cover the Engine/API, included starter CLI, authors, compilers, template servers, schemas, packs and examples. Published Platform products are supported separately; see [support](.github/SUPPORT.md).

## Workflow

1. Read the owning package README, contracts and tests. Choose the system that owns the change.
2. Work on a topic branch from `develop`; maintainers may work on `develop`. Open contributor pull requests into `develop`. Do not push to or merge `main` without maintainer instruction.
3. Agree behavior changes before implementing them. An approved documentation cleanup does not authorize deleting capabilities or weakening tests.
4. Update affected code, examples, tests and documentation together. Explain any conclusion that a change has no documentation impact.
5. Run `bun run check`, and `bun run check:examples` for changes affecting the runnable examples. Run `bun run check:docs` after documentation changes. Report failed or skipped proofs honestly.
6. Use conventional commits and DCO sign-off: `git commit -s`. See [.github/DCO](.github/DCO).

CI triggers stay on `main` pushes and pull requests into `main`. `develop` is integrated through a pull request; do not expect CI there.

## Official packs

Follow the [required output structure](packs/README.md#required-output-structure) for every language. Reject flat cross-domain output and redundant generated definitions.

Work on official packs under `packs/<layout>/<purpose>/<name>/` on `develop`. Choose `inject` for a contribution to an existing project or `unit` for a generated unit root. Keep the manifest, templates and usage documentation together. Preserve existing keys and paths when updating a pack because project manifests reference them directly. Keep consumer names and destination paths in the consuming project’s `dryv.yaml`.

See the [official pack guide](packs/README.md) for a Git activation example. The runnable examples have their own fixtures under [examples/packs](examples/packs/); `bun run check:examples` exercises those examples.

## Standards and procedures

- [Coding and approval rules](docs/contributing/development/coding.md).
- [Testing and evidence](docs/contributing/development/testing.md).
- [Documentation maintenance](docs/contributing/documentation/maintenance.md) and [Markdown profile](docs/contributing/documentation/markdown.md).
- [Repository tooling](docs/contributing/development/tooling.md) and [release procedure](docs/contributing/releases.md).
- [Scoped example rules](examples/AGENTS.md): read before changing Todo, Store or their packs.

Run `bun run setup --runtime bun --python-manager uv` for contributor dependencies. Use `bun run source` to list component actions. Contributor tests use `bun:test` and uv-managed development environments. Generation alone also supports Node/Deno and venv + pip; see [runtime setup](docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup). Docker is optional for container checks.

## Report an issue

Use the [issue forms](https://github.com/dryvcode/dryv/issues/new/choose). Include exact commands, versions, diagnostics and the smallest reproducer. Todo is the first runnable reproduction target; the Engine quickstart fixture is for API/IR-only reports. Report vulnerabilities through [security](.github/SECURITY.md), not public issues.

Keep dependencies permissively licensed; include manifests and lockfiles together. Keep `LICENSE` and `NOTICE`, follow the [code of conduct](.github/CODE_OF_CONDUCT.md), and respect [trademarks](docs/contributing/branding.md).
