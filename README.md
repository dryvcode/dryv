# Dryvcode

Define software intent once. Dryv compiles Python or TypeScript declarations into canonical Runtime IR, then uses packs to plan and generate code deterministically.

```text
Author → Compiler → Runtime IR → Engine + template servers → Client applies output
```

This Apache-2.0 repository contains the Engine/API, author SDKs and compilers, four template servers, schemas, a starter CLI, and runnable examples. It works without a Platform account or checkout. The separately published Platform CLI, editors and hosted services have their own documentation; see [distribution](docs/documentation/reference/distribution.md).

## Setup: use available tools

Generation needs **Node >=22.18.0 with npm >=10.9.3, Bun >=1.4.2, or Deno

> =2.5.6**, plus Python 3.11–3.14 and Git. On POSIX, setup detects installed tools:

```bash
sh scripts/check.sh setup
sh scripts/check.sh --entry cli --help
```

On a fresh checkout it selects the first supported runtime in this order: Bun,
Node, Deno. It uses uv >=0.9.0 when available, otherwise venv + pip >=24.0.
Successful choices are cached in ignored `.dryv/setup.json` and reused after
checking availability. Unavailable cached tools fall back to available ones;
explicit choices fail with a diagnostic if unavailable. Setup always reruns builds
and dependency installation; the cache stores preferences, not a reason to skip work.

The contributor workflow still uses Bun + uv. Install both and pass
`--python-manager uv` when setting up contributor environments. For generation,
choose your own tools below or let setup detect them.

## Choose another generation toolchain

The starter CLI can run on Node.js, Bun or Deno. Choose the JavaScript runtime and
Python installer independently: any runtime can use standard venv + pip or uv.
From the checkout, choose one setup command:

```bash
# Node >=22.18.0 + npm >=10.9.3, with venv + pip
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3
node source/cli/dist/bin/dryv.js --help

# Bun >=1.4.2, with venv + pip instead of uv
bun source/sdk/commands/orchestrate.ts setup --runtime bun --python-manager pip --python python3
bun source/cli/dist/bin/dryv.js --help

# Deno >=2.5.6, with venv + pip
deno run -A source/sdk/commands/orchestrate.ts setup --runtime deno --python-manager pip --python python3
deno run -A source/cli/dist/bin/dryv.js --help
```

Setup supports Python 3.11–3.14; the pip path uses pip >=24.0 inside a virtual
environment. On Windows, pass `--python python` or the full interpreter path.
Node and Deno generation do not require Bun or uv. On POSIX, `npm run setup --
--runtime node --python-manager pip` is also available. The direct commands work
from any current directory when given the setup file's absolute path.

Direct setup uses its invoking runtime; the shell launcher uses the cached runtime
before automatic detection. `--runtime` takes precedence over exported
`DRYV_RUNTIME`, which takes precedence over the cache. `--python-manager` overrides
the cached or detected Python installer independently. For example:

```bash
sh scripts/check.sh setup --runtime node --python-manager pip
DRYV_RUNTIME=node sh scripts/check.sh --entry cli validate --root /path/to/project
```

`npm run setup -- --runtime node --python-manager pip` also works on POSIX.
The npm script alone does not select Node if Bun is preferred by detection or cache.
`npm run dryvx -- <command>` uses the same launcher and cached choice.

After setup, replace `bun run dryvx` in generation instructions with your selected
client command; all arguments stay the same:

| Runtime | Client command                                      |
| ------- | --------------------------------------------------- |
| Node.js | `node source/cli/dist/bin/dryv.js <command>`        |
| Bun     | `bun source/cli/dist/bin/dryv.js <command>`         |
| Deno    | `deno run -A source/cli/dist/bin/dryv.js <command>` |

Setup builds the client, author/compiler and JavaScript renderers, installs local
Python packages, and writes machine-specific launch settings under ignored
`.dryv/`. Use `--venv <directory>` for another tool environment and
`--template-port-base <port>` for another group of four renderer ports. Rerun setup
after moving a checkout. Project initialization adds the configured staging path
to `.gitignore` without replacing existing entries.

See the [starter CLI guide](docs/documentation/guides/operations/starter-cli.md)
for supported versions, complete generation commands and runtime limitations.
The example runners, source development runner and contributor quality suite still
require Bun and uv. Their tooling has not been ported to Node/Deno or pip; a pack's
own commands may also require specific tools.

## Run an application with Bun + uv

Using the default toolchain, run from a Git checkout:

```bash
bun run setup --runtime bun --python-manager uv
bun run example:todo
```

Open the printed local address (default `http://127.0.0.1:8001`); `/docs` is the interactive API page. Ctrl+C stops the application. First runs install dependencies and need network access. The runner starts a local Engine when needed.

[Todo](examples/todo/README.md) is authored in TypeScript. [Store](examples/store/README.md), started with `bun run example:store`, demonstrates Python authoring and multiple applications. Their shared [Backend and Web packs](examples/README.md#packs) generate FastAPI/Pydantic, SQLite, Zod and typed clients. Business logic and UI stay handwritten.

Follow [first generation](docs/documentation/tutorials/first-generation.md), then [build and test a pack](docs/documentation/tutorials/first-pack.md). Generated output, copied packs and local databases are ignored. Never edit generated output as source; see [running examples](docs/documentation/guides/applications/running-examples.md) before resetting local data.

## Develop with Bun + uv

```bash
bun run dev                 # Engine API and four template servers from source
bun run check               # formatting, lint, types, tests, builds, smokes and docs
bun run check:examples      # pack proofs and both runnable applications
bun run check:docs          # tracked Markdown, catalog, links and managed examples
bun run source engine test  # target one component
```

The included CLI is `bun run dryvx <command>`, never published. The [starter CLI guide](docs/documentation/guides/operations/starter-cli.md) describes trust, temporary Engines, previews and writes. Source development includes Liquid; the published Engine image bundles Jinja and Handlebars only.

## Documentation and contribution

- [Documentation index](docs/README.md): tutorials, guides, concepts and precise references.
- [Architecture](docs/documentation/concepts/architecture/overview.md), [IR](docs/documentation/reference/ir/README.md), [template context](docs/documentation/reference/context/README.md).
- [Contributing](CONTRIBUTING.md), [agent rules](AGENTS.md), [release notes](docs/CHANGELOG.md).
- [Support](.github/SUPPORT.md), [security](.github/SECURITY.md), [code of conduct](.github/CODE_OF_CONDUCT.md), [governance](.github/GOVERNANCE.md).

Work targets `develop`; only `main` publishes. GitHub Actions run on pushes to `main` and pull requests into `main`. Run checks locally before requesting integration. Contracts evolve in place at `v1alpha1`; SDK/package release numbers are separate.

## License and trademarks

Created and maintained by [Alidantech Org](https://alidantech.org). Code is [Apache-2.0](LICENSE); retain [NOTICE](NOTICE). The Dryv/Dryvcode names and logos identify the project and are not granted under the code license. See [branding and trademarks](docs/contributing/branding.md).
