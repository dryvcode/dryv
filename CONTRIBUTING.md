# Contributing to Dryv

Thank you for helping. This guide tells you what lives in this repository, how to set it up, how to check your change, and how a change gets merged. Please also read the [Code of Conduct](.github/CODE_OF_CONDUCT.md).

## What this repository is, and what it is not

This is the open source part of Dryv, licensed under [Apache-2.0](LICENSE).

| In this repository                                                   | Not in this repository                                   |
| -------------------------------------------------------------------- | -------------------------------------------------------- |
| The Engine (`dryv`) and its HTTP/WebSocket API (`dryv.api`)          | The `dryv` command-line client                           |
| Authoring SDKs and compilers (Python and TypeScript)                 | The VS Code extension                                    |
| Template servers (Jinja, Handlebars, Liquid, Mustache)               | The documentation website                                |
| JSON schemas, packs, examples and regression fixtures                | The Dryv Platform services (accounts, registry, hosting) |
| Docs source (Markdown under `docs`), container recipes, repo scripts | Desktop and mobile apps                                  |

Everything here builds, runs and is tested **without a Platform checkout**. The Platform CLI, editor extensions and hosted services are distributed separately (installation: https://docs.dryvcode.com); see [DISTRIBUTION.md](docs/reference/distribution.md) for the full split. Issues about those products do not belong here: see [Where to report what](#where-to-report-what).

A few steps run `dryv generate` (the pack fixtures and the generated-output checks). They use the starter CLI in `source/cli`; set `DRYV_CLI` to use another client (see [Checks that need a CLI](#checks-that-need-a-cli)).

## Set up

You need:

- [Bun](https://bun.sh) 1.4.2 (the version in `package.json`)
- [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer (uv installs the interpreter for you)
- git. Docker is optional (only for the container images), Dart and Flutter only matter for the CLI-driven pack fixtures.

```bash
git clone https://github.com/dryvcode/dryv.git
cd dryv
bun run setup        # bun install, then uv sync in every Python project
```

Optional: `cp .env.example .env` to change the engine port (`DRYV_ENGINE_PORT`, default 8750) or the generation limits.

Start the engine with its four template servers, restarted when engine, API or template-server code changes:

```bash
bun run dev                       # http://127.0.0.1:8750
curl -s http://127.0.0.1:8750/    # discovery document: {"kind":"DRYV_API", ...}
curl -s http://127.0.0.1:8750/health
```

With the engine running, validate and plan a sample project using the starter CLI:

```bash
cp -r source/engine/python/engine/tests/fixtures/projects/quickstart /tmp/dryv-quickstart
git -C /tmp/dryv-quickstart init -q && git -C /tmp/dryv-quickstart add -A
bun run dryvx trust --root /tmp/dryv-quickstart --yes
bun run dryvx validate --root /tmp/dryv-quickstart
bun run dryvx plan --root /tmp/dryv-quickstart
```

The engine needs no key or token. `bun run dev` binds it to `127.0.0.1`; never expose it to a network.

## Repository layout

| Path                                                     | What it holds                                                    | Toolchain   |
| -------------------------------------------------------- | ---------------------------------------------------------------- | ----------- |
| `source/engine/python/engine`                            | Runtime IR, validation, planning, context, generation (`dryv`)   | Python / uv |
| `source/engine/python/api`                               | Transport, sessions, orchestration (`dryv.api`)                  | Python / uv |
| `source/plugins/authoring/python/{author,compiler}`      | Python author SDK and compiler                                   | Python / uv |
| `source/plugins/authoring/typescript/{author,compiler}`  | TypeScript author SDK and compiler                               | Bun         |
| `source/plugins/templating/jinja`                        | Jinja template server                                            | Python / uv |
| `source/plugins/templating/{handlebars,liquid,mustache}` | Handlebars, Liquid and Mustache template servers                 | Bun         |
| `source/schemas`                                         | Published JSON schemas                                           | none        |
| `examples/todo`, `examples/store`                        | Runnable example applications, authored in TypeScript and Python | mixed       |
| `examples/packs`                                         | The two packs they use, each with `tests/` fixtures              | none        |
| `deploy`                                                 | Published Engine container recipe                                | Docker      |
| `assets/branding`                                        | Logo, icons, colours and type                                    | ImageMagick |
| `scripts`                                                | Four shell launchers: dev, check, source and release             | POSIX sh    |
| `source/sdk`                                             | Repository command implementations, checks and tests             | Bun, Python |
| `docs`                                                   | Documentation source (architecture, guides, reference, ADRs)     | Markdown    |

The architecture is `Authoring → canonical Runtime IR → template packs → generated output`. Decide which system owns a behaviour before you edit. [`AGENTS.md`](AGENTS.md) lists the invariants (the Runtime IR is the only semantic authority; template servers never decide paths; no `dict[str, Any]` past the parsing boundary; no parent-relative imports). They apply to people as much as to agents.

## Check your change

Run what applies to the files you touched; run `bun run check` before you open a pull request.

| What                                  | Command                                                                               |
| ------------------------------------- | ------------------------------------------------------------------------------------- |
| Everything that works without a CLI   | `bun run check` (format check, lint, typecheck, tests, builds, smokes, docs, scripts) |
| One component                         | `bun run source <component> <action>` (run `bun run source` to list them)             |
| Format (write) / format check         | `bun run format` / `bun run format:check`                                             |
| Lint                                  | `bun run lint`                                                                        |
| Typecheck (TypeScript, mypy, Pyright) | `bun run typecheck`                                                                   |
| Import rule                           | `bun run check:imports`                                                               |
| Python wheel namespace isolation      | `bun run check:python-packages`                                                       |
| All unit tests                        | `bun run test`                                                                        |
| Docs links and paths                  | `bun run check:docs`                                                                  |
| Repository script tests               | `bun run test:orchestration`                                                          |
| Pack fixtures and both examples       | `bun run check:examples`                                                              |
| Container images                      | `bun run check:infra` (needs Docker)                                                  |

Individual suites:

```bash
# Python (run in the package directory, or `bun run source <component> test`)
(cd source/engine/python/engine          && uv run pytest -q)   # engine, ~1000 tests
(cd source/engine/python/api             && uv run pytest -q)   # API
(cd source/plugins/authoring/python/author   && uv run pytest -q)
(cd source/plugins/authoring/python/compiler && uv run pytest -q)
(cd source/plugins/templating/jinja      && uv run pytest -q)

# TypeScript (author, compiler, handlebars, liquid, mustache)
bun run source author typescript test
bun run source compiler typescript test
bun run source handlebars test        # likewise liquid, mustache

# Repository scripts
bun run test:orchestration
```

The TypeScript compiler builds against the author, so build the author first if you run a compiler command by hand (`bun run source author typescript build`). `bun run check` does this for you.

### Checks that need a CLI

`source/sdk/checks/packs.ts`, `source/sdk/checks/examples.ts --verify-generated` and `source/sdk/tests/integration/core-journey.ts` run `dryv trust|build|generate|plan|status`. They use the starter CLI in `source/cli` (Engine only, never published; it starts a temporary Engine when none runs):

```bash
# optional: use another client instead of the starter CLI
# export DRYV_CLI=/path/to/dryv.ts   # a TypeScript entry point (run with Bun) or an executable
bun source/sdk/checks/packs.ts zod     # one pack fixture; --all runs every pack
bun source/sdk/checks/examples.ts --verify-generated
```

If the starter CLI cannot be found they print `skipped, no dryv CLI found` and exit 0; `DRYV_REQUIRE_CLI=1` makes that a failure. A pull request that changes a pack should say whether you ran its fixture; if you cannot, a maintainer will.

Repository tooling belongs in `source/sdk/commands`, `source/sdk/checks`, and `source/sdk/tests`. Keep `scripts/` limited to the four shell launchers; see [the tooling guide](source/sdk/README.md).

## Coding standards

The tools enforce most of this, so run them rather than memorising it.

**TypeScript and JSON** ([Biome](biome.json) 2.5, config in `biome.json`): two-space indent, double quotes, semicolons, the `recommended` lint rules, TypeScript `strict`. Use configured aliases (`#/…`, `#root/…`, `#repo/…`) and same-directory imports. **Parent-relative imports (`../`) are forbidden.**

**Python** (Ruff and mypy/Pyright, config in each `pyproject.toml`): line length 100, double quotes, Ruff rule sets `E`, `F`, `I`, `UP`, `B`, `SIM`, `RUF` and `TID252`; mypy `strict` with the pydantic plugin; Pyright runs with each package's own virtual environment (`bun run typecheck:python`). Target Python 3.11. Imports stay `dryv` and `dryv.api`, not repository paths. Use typed Pydantic models for known shapes; do not pass `dict[str, Any]` around.

**Markdown and YAML** are formatted with Prettier (`bun run format`).

Do not silence a rule to make a check pass; fix the cause. The version family is `v1alpha1`, evolved in place: do not add `v1alpha2`, `v2`, aliases or migration layers.

## Commits, branches and pull requests

**Commit messages** follow Conventional Commits, as in `git log`:

```text
feat(engine): support json string format in persistence schemas
fix(compiler): release 0.1.1 so the published package depends on @dryvcode/author
docs: point the clients note at the moved server setup
chore(license): license the whole repository under Apache-2.0
test: keep the IR fixtures with the engine before the apps are removed
```

Format: `type(scope): imperative subject`, no trailing period, about 72 characters. Types in use: `feat`, `fix`, `docs`, `test`, `chore`, `refactor`. Scope is optional and names the component (`engine`, `api`, `author`, `compiler`, `schemas`, `packs`, `jinja`, and so on). Use the body to say why, not what. Every commit carries a sign-off (see [Sign your work](#sign-your-work-dco)).

**Workflow:**

1. Fork the repository (or, for maintainers, branch in it) and create a topic branch from `develop`: `feat/short-name`, `fix/short-name` or `docs/short-name`.
2. Make a focused change with its tests and docs. Keep unrelated cleanups in separate pull requests.
3. Run `bun run check` (and the extra steps above that your change needs).
4. Push the branch and open a pull request into `develop`, filling in the template. Link the issue it closes.
5. Respond to review. Maintainers squash or rebase merges; keep your history tidy where you can.

For anything large (a new contract, a new template server, a change to the Runtime IR), open an issue first so we can agree on the design before you spend time on it.

### Sign your work (DCO)

This project uses the [Developer Certificate of Origin](.github/DCO) (DCO) instead of a contributor license agreement. By adding a `Signed-off-by` line you certify that you wrote the change or have the right to submit it under the project's license. Sign every commit:

```bash
git commit -s -m "fix(engine): reject empty pack keys"
# adds: Signed-off-by: Your Name <you@example.com>   (your real name and email from git config)
```

Forgot? `git commit --amend -s --no-edit` for the last commit, or `git rebase --signoff develop` for a branch. There is no bot; a maintainer checks the sign-off during review. Pull requests with unsigned commits are not merged.

### License and dependencies

Dryv is [Apache-2.0](LICENSE). By contributing you agree that your contribution is licensed under it (Apache-2.0 section 5). Keep the [NOTICE](NOTICE) file. Every published package carries a copy of `LICENSE` and `NOTICE`, and every manifest declares `Apache-2.0`.

- Do not copy code you cannot relicense under Apache-2.0. Say where any third-party code or data came from.
- A new dependency must be under a permissive license (Apache-2.0, MIT, BSD, ISC and similar). Strong-copyleft licenses (GPL, AGPL) are not accepted. Explain in the pull request why the dependency is needed, and keep the lockfiles (`bun.lock`, `uv.lock`) in the same commit.
- Do not add the Dryv name or logo to a fork's product in a way that suggests it is the official one. See the trademark note in the [README](README.md#license-and-trademarks).

## Common changes

### A pack, or a change to a pack

Packs live in `examples/packs/<name>/`. Each has a `dryv.pack.yaml` manifest, `templates/`, a README and `tests/` with a fixture (`tests/check.sh`, `tests/fixture/`) that generates output from the Runtime IR in `source/engine/python/engine/tests/fixtures/ir/` or a project fixture and checks it (typecheck, tests).

1. Read the pack's README and its `dryv.pack.yaml`. Check the schema at `source/schemas/dryv.pack.schema.json` and the context reference in `docs/reference/context/`.
2. Edit the templates and the manifest. Keep generated output deterministic: no timestamps, no unordered iteration.
3. Update the fixture and `tests/check.sh` so the generated output is still verified.
4. `bun run format` (Prettier checks pack YAML) and `bun run check:docs` if you touched docs.
5. Run the fixture with a CLI if you can (`bun source/sdk/checks/packs.ts <name>`); the Engine can plan the pack without one. The engine tests plan each reusable pack, so also run `(cd source/engine/python/engine && uv run pytest -q)`.
6. Keep the public collection at two packs; broader packs belong in the separate packs repository. For an approved replacement, update the list in `examples/README.md` and give it a README that states what it needs and provides and what is not covered.

### A template-server change

The four servers implement the same protocol (`dryv.templates/v1alpha1`): `source/plugins/templating/jinja` (Python) and `handlebars`, `liquid`, `mustache` (TypeScript). They only analyse and render their own syntax; they never decide paths or touch the workspace.

1. Change the server and add or update its tests (`uv run pytest -q`, or `bun run source <server> test`).
2. If you change the protocol or a server's capabilities, update the other servers or the engine's expectations in the same pull request, and the docs under `docs/guide/concepts/templating.md` and `docs/reference/`.
3. Run `bun run dev` and check `curl -s http://127.0.0.1:8750/`: all four servers must report `"ready": true`.
4. Run the engine and API suites, since they exercise the servers.

### Docs

Documentation source is Markdown in `docs` (guides, reference, decisions); package READMEs live beside the code. Start at [`docs/README.md`](docs/README.md).

- Pages under `docs` use plain Markdown without required frontmatter.
- Write for the reader who does not know the codebase; state what is verified and what is not. Do not claim a capability without a test.
- Run `bun run check:docs` (links and referenced paths) and `bun run format` before you push.
- Documentation that describes the CLI, the VS Code extension or the Platform belongs to those products; here, link to the Platform's docs rather than restating them.

## Where to report what

| You found…                                                                                           | Report it…                                                                                           |
| ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| A bug in the engine, API, authoring SDKs, compilers, template servers, schemas, packs or examples    | In this repository: [new bug report](https://github.com/dryvcode/dryv/issues/new/choose)             |
| A feature idea for those                                                                             | In this repository: [new feature request](https://github.com/dryvcode/dryv/issues/new/choose)        |
| A mistake or gap in this repository's docs                                                           | In this repository: the docs issue form, or a pull request                                           |
| A security vulnerability                                                                             | **Not in a public issue.** Follow [SECURITY.md](.github/SECURITY.md)                                 |
| A problem with the `dryv` CLI, the VS Code extension, the website, accounts, the registry or hosting | The Dryv Platform support channel; see [SUPPORT.md](.github/SUPPORT.md). Such issues are closed here |

### Reporting a bug well

Search the existing issues first. Then include: what you ran (exact commands), what you expected, what happened (full error text or the engine's diagnostics), the versions (`bun --version`, `uv --version`, the commit you built from), your OS, and the smallest project or Runtime IR that shows it. The quickstart project (`examples/projects/quickstart`) is a good starting point for a reproduction against the engine API.

## Recognition and governance

Decisions are made as described in [GOVERNANCE.md](.github/GOVERNANCE.md). Contributors are credited in the git history and in release notes. Thank you for making Dryv better.
