# Dryvcode

Dryvcode (short: **Dryv**) is a deterministic software-generation engine built on the DRY principle: Don't Repeat Yourself, applied across every layer and stack of a system.

You define software meaning once, such as schemas, operations, workflows, and views. Dryv compiles that meaning into one canonical **Runtime IR**, then generates source code, configuration, and whole projects from it through reusable template packs.

```text
Authoring  →  Canonical Runtime IR  →  Template packs  →  Generated output
```

Dryv doesn't depend on any particular language, framework, or runtime. Generation is designed to remain explainable: a generated artifact should be traceable back to the deterministic causes that produced it, and a change should be attributable to the Runtime IR, usage configuration, pack, template, renderer or workspace state that caused it.

## Cause → effect

Dryv treats generation as a cause-and-effect system, not a black-box file writer.

```text
CAUSE
Runtime IR · usage · pack · template · renderer
                         ↓
                      EFFECT
          planned and generated artifacts
```

The goal is full generation auditability: users and tools should be able to understand **why an artifact exists, why it changed, what generated structures depend on it, and what inputs caused the change**. Explanations come from the same deterministic planning, context and tracing contracts that drive generation; clients present that evidence rather than inventing it.

The Canonical Runtime IR remains the only semantic authority. Authoring source locations, compiler identity and other metadata may improve provenance, but they do not become competing software meaning.

See [Cause and effect in generation](docs/guide/cause-and-effect.md) and [Tracing and determinism](docs/reference/general/tracing.md).

## What is in this repository

This is the open source part of Dryv, licensed under [Apache-2.0](LICENSE). It runs and is tested on its own: you do not need the Platform `dryv` CLI, the VS Code extension or any Platform service. A starter CLI for the Engine is included.

| Path                          | Contents                                                           | Toolchain   |
| ----------------------------- | ------------------------------------------------------------------ | ----------- |
| `source/engine/python/engine` | Runtime IR, validation, planning, context, generation (`dryv`)     | Python / uv |
| `source/engine/python/api`    | Transport, sessions, orchestration (`dryv.api`)                    | Python / uv |
| `source/plugins/authoring/*`  | Author SDKs and compilers (Python, TypeScript)                     | uv / Bun    |
| `source/plugins/templating/*` | Template servers (Jinja, Handlebars, Liquid, Mustache)             | uv / Bun    |
| `source/schemas/`             | Published JSON schemas                                             | none        |
| `examples/`                   | Two runnable example applications and the two packs they use       | mixed       |
| `deploy/`                     | Published Engine container image                                   | Docker      |
| `source/cli`                  | Starter CLI: clone and run, Engine only, never published           | Bun         |
| `source/sdk/`                 | Repository commands, checks and tests                              | Bun         |
| `assets/branding/`            | Logo, icons, colours and type ([guide](assets/branding/README.md)) | ImageMagick |
| `docs/`                       | Documentation source                                               | Markdown    |

**Not in this repository:** the published Platform `dryv` CLI, editor extensions and hosted services are distributed separately. See https://docs.dryvcode.com, and [DISTRIBUTION.md](docs/reference/distribution.md) for what this repository publishes. The starter CLI in `source/cli` is for working with this repository only: `bun run dryvx <command>` (see [the starter CLI guide](docs/guide/starter-cli.md)). Pack and example checks use it by default, or the CLI named by `DRYV_CLI` (see [`.env.example`](.env.example)).

## Quickstart

You need [Bun](https://bun.sh) 1.4.2, [uv](https://docs.astral.sh/uv/) and git.

```bash
git clone https://github.com/dryvcode/dryv.git && cd dryv
bun run setup     # bun install, then uv sync in every Python project
bun run dev       # the Engine API on http://127.0.0.1:8750 with the four template servers
```

### Run an example

After `bun run setup`, one command generates an example and starts it. No database server, key or running Engine is needed:

```bash
bun run example:todo               # prints http://127.0.0.1:8001 (API page at /docs)
bun run example:store              # prints http://127.0.0.1:8002
bun run example todo install       # install its dependencies only
bun run example todo generate      # generate only
bun run example todo test          # generate, then run its tests and type checks
bun run example todo check         # check formatting, lint and types of handwritten code
bun run example todo check --fix   # fix formatting and lint, then check types
bun run example todo reset         # delete its _generated/ and data/
```

Add `--open` to open the browser, or set `PORT` to use another port. Ctrl+C stops everything.

### Try the starter CLI

No keys, no login, no Platform. It starts and stops a temporary local Engine by itself (default `http://127.0.0.1:8750`), so `bun run dev` is optional here. Use a scratch copy so nothing is written into the repository:

```bash
bun run setup
bun run dryvx --help
cp -r source/engine/python/engine/tests/fixtures/projects/quickstart /tmp/dryv-quickstart
git -C /tmp/dryv-quickstart init -q && git -C /tmp/dryv-quickstart add -A
bun run dryvx trust --yes --root /tmp/dryv-quickstart
bun run dryvx validate --root /tmp/dryv-quickstart
bun run dryvx plan --root /tmp/dryv-quickstart
bun run dryvx generate --dry-run --root /tmp/dryv-quickstart
bun run dryvx generate --yes --root /tmp/dryv-quickstart
```

Errors, packs and Engine options: [the starter CLI guide](docs/guide/starter-cli.md). It is not published and is not the official `dryv` command.

### Talk to the Engine directly

With `bun run dev` running, inspect the Engine directly:

```bash
curl -s http://127.0.0.1:8750/            # discovery and template-server readiness
curl -s http://127.0.0.1:8750/health      # API health
```

The API accepts an in-memory project workspace at `POST /v1/validate` and `POST /v1/plan`.
See the [API guide](docs/guide/systems/api.md) for its contracts. To validate or plan a
project directory from this checkout, use the starter CLI commands above.

A Dryv project is anchored by a `dryv.yaml` at its root. See [the examples](examples/README.md) for complete applications, starting with [`todo`](examples/todo/README.md).

## Development

```bash
bun run format           # Biome, Prettier, and Ruff formatters
bun run format:check     # verify formatting without edits
bun run lint             # Biome and Ruff lint, import boundaries
bun run typecheck        # TypeScript, mypy and Pyright
bun run test             # Bun and pytest suites
bun run check            # all of the above plus builds, smokes, docs and script tests
bun run check:examples   # render the pack fixtures and verify both examples end to end
bun run check:infra      # Docker image builds and health checks (needs Docker)
```

`bun run check` is what a pull request must pass, and it needs no CLI. Aggregate checks run independent steps and report all failures. Target one component with the dispatcher: `bun run source` lists the components and actions, for example `bun run source engine test` or `bun run source author typescript build`. Forward arguments after `--`.

Repository tooling lives in [source/sdk](source/sdk/README.md); `scripts/` contains four shell launchers.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full guide: layout, coding standards, how to run each test suite, commit style and the pull request workflow.

## Documentation

- [Release notes (0.1.0)](docs/CHANGELOG.md): what is in the first release.
- [Docs index](docs/README.md): where everything is.
- [Architecture](docs/guide/architecture.md): the three tiers and the repository layout.
- [Cause and effect](docs/guide/cause-and-effect.md): generation auditability and change attribution.
- [Contributing](CONTRIBUTING.md), [Code of Conduct](.github/CODE_OF_CONDUCT.md), [Security](.github/SECURITY.md), [Governance](.github/GOVERNANCE.md) and [Support](.github/SUPPORT.md).
- [Agent rules](AGENTS.md): architecture invariants for AI agents and contributors.

## Naming

The project is named **Dryvcode**. Its short form, **`dryv`**, is used wherever it fits.

| Use                                                             | Name                                                                                                        |
| --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Product and brand, website, npm scope, VS Code publisher        | **Dryvcode**: `dryvcode.com`, `@dryvcode/*`, `github.com/dryvcode`                                          |
| Command, project files, repository, Python packages and imports | **`dryv`**: `dryv plan`, `dryv.yaml`, `dryv.ir.yaml`, `dryv.pack.yaml`, `dryvcode/dryv`, `dryv`, `dryv.api` |

The rule is simple: use `dryv` where it's available, and `dryvcode` where it isn't.

## CI

GitHub Actions run only for `main`: pushes to `main` and pull requests into `main`. Day-to-day work lands on `develop`, and `develop` is merged into `main`, the only branch that publishes. [`ci.yml`](.github/workflows/ci.yml) runs everything that works from this repository alone: format and lint, typechecks, the Python and TypeScript test suites, the repository script tests, the docs checks, an engine smoke test (start the engine, call it, send the quickstart project) and the example checks. The `packs and examples` workflow runs `bun run check:examples`, with the starter CLI unless a `DRYV_CLI` repository variable points at another.

> Keep `branches: [main]` on the `push` and `pull_request` triggers of every workflow in `.github/workflows/`.

## Status

Pre-release. Contracts are at `v1alpha1` and change in place.

## License and trademarks

Dryv is created and maintained by [Alidantech Org](https://alidantech.org). Dryv is open source under the [Apache License 2.0](LICENSE). Use it, change it and ship it, including commercially; keep the license text and the [NOTICE](NOTICE) so the authors are credited, and say which files you changed. Contributions are accepted under the same license with a [Developer Certificate of Origin](.github/DCO) sign-off ([CONTRIBUTING.md](CONTRIBUTING.md)).

The Apache license does not grant trademark rights. Section 6 of the license says it does not permit use of the licensor's trade names, trademarks, service marks or product names, except to describe the origin of the work and to reproduce the NOTICE. The names **Dryv** and **Dryvcode** and the logo in [`assets/branding`](assets/branding/README.md) identify this project and Alidantech Org's products. You may say that your project uses or is built with Dryv (the [badge](assets/branding/badge/built-with-dryv.svg) is there for that), but please do not use the name or logo for a fork, a product or a service in a way that suggests it is the official Dryv or that Alidantech Org endorses it. If you publish a modified version, give it its own name. The Dryv name and logo are trademarks and are not licensed under Apache-2.0; see [`assets/branding/TRADEMARKS.md`](assets/branding/TRADEMARKS.md).

## Clients

A starter `dryv` CLI lives in `source/cli` (clone and run, never published: `bun run dryvx <command>`, see [the guide](docs/guide/starter-cli.md)). The Platform `dryv` CLI, editor extensions and the documentation site are distributed separately; see https://docs.dryvcode.com. Contributors run the engine from source (`bun run setup`, then `bun run dev`) as shown in the quickstart. The checks in `source/sdk/checks` that run a `dryv` command use the starter CLI by default, or the one named by `DRYV_CLI`.
