# Dryvcode

Define software intent once. Dryv compiles Python or TypeScript declarations into canonical Runtime IR, then uses packs to plan and generate code deterministically.

```text
Author → Compiler → Runtime IR → Engine + template servers → Client applies output
```

This Apache-2.0 repository contains the Engine/API, author SDKs and compilers, four template servers, schemas, a starter CLI, and runnable examples. It works without a Platform account or checkout. The separately published Platform CLI, editors and hosted services have their own documentation; see [distribution](docs/documentation/reference/distribution.md).

## Run an application

Install Bun and uv, then run from a Git checkout:

```bash
bun run setup
bun run example:todo
```

Open the printed local address (default `http://127.0.0.1:8001`); `/docs` is the interactive API page. Ctrl+C stops the application. First runs install dependencies and need network access. The runner starts a local Engine when needed.

[Todo](examples/todo/README.md) is authored in TypeScript. [Store](examples/store/README.md), started with `bun run example:store`, demonstrates Python authoring and multiple applications. Their shared [Backend and Web packs](examples/README.md#packs) generate FastAPI/Pydantic, SQLite, Zod and typed clients. Business logic and UI stay handwritten.

Follow [first generation](docs/documentation/tutorials/first-generation.md), then [build and test a pack](docs/documentation/tutorials/first-pack.md). Generated output, copied packs and local databases are ignored. Never edit generated output as source; see [running examples](docs/documentation/guides/applications/running-examples.md) before resetting local data.

## Develop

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
