---
{
  id: DOC-DISTRIBUTION,
  name: "Distribution",
  type: documentation,
  extra: { status: stable, updated: 2026-12-08 },
}
---

# Distribution: what this repository publishes

Dryv is open source under Apache-2.0 (see [LICENSE](../../LICENSE) and [NOTICE](../../NOTICE)). This repository holds the engine, its HTTP API, the authoring SDKs and compilers, the template servers, schemas, packs and examples. The Platform `dryv` CLI, editor extensions such as the VS Code extension, the website and hosted services (the Dryv Platform) are distributed separately; see https://docs.dryvcode.com. Nothing here needs them, and nothing here calls them. This repository also holds a starter CLI in [`source/cli`](../../source/cli/README.md): it is for cloning and running here, it talks only to the Engine, and it is never published (private package, no release wiring).

## What is published from here

| Artifact                                                                   | Registry                                                                              | Tag                  | Workflow                                                                                                             |
| -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- | -------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `@dryvcode/author` (TypeScript authoring SDK)                              | npm                                                                                   | `author-ts-vX.Y.Z`   | [`release.yml`](../../.github/workflows/release.yml)                                                                 |
| `@dryvcode/compiler` (TypeScript compiler)                                 | npm                                                                                   | `compiler-ts-vX.Y.Z` | `release.yml`                                                                                                        |
| `dryv-author` (Python authoring SDK)                                       | PyPI, trusted publishing                                                              | `author-py-vX.Y.Z`   | `release.yml`                                                                                                        |
| `dryv-compiler` (Python compiler)                                          | PyPI, trusted publishing                                                              | `compiler-py-vX.Y.Z` | `release.yml`                                                                                                        |
| `ghcr.io/dryvcode/dryv-engine` (engine, API and the four template servers) | GHCR (`:X.Y.Z`, `:latest` on tags, `:main` on merges)                                 | `engine-vX.Y.Z`      | [`engine-image.yml`](../../.github/workflows/engine-image.yml)                                                       |
| Template-server images (Jinja, Handlebars, Liquid, Mustache)               | built by anyone with `docker build`                                                   | none                 | recipes in [`sdk/deploy/template-servers`](../../sdk/deploy/template-servers/README.md); not published by a workflow |
| Packs                                                                      | published from the separate `dryvcode/packs` repository to https://packs.dryvcode.com | n/a                  | sources and fixtures in `examples/packs`, checked by [`packs.yml`](../../.github/workflows/packs.yml)                |

Setup (secrets, environment, PyPI publishers) and the release procedure are in [`.github/PUBLISHING.md`](../../.github/PUBLISHING.md). `bun run release X.Y.Z` checks versions and creates the tags in batches of three (`--push` publishes).

CI workflows that publish nothing: [`ci.yml`](../../.github/workflows/ci.yml) (format, lint, typecheck, tests, docs, engine smoke and example checks, all without a CLI) and [`packs.yml`](../../.github/workflows/packs.yml) (renders every pack fixture and checks the example projects; needs a CLI for the generating steps).

## Running the engine locally

```bash
bun run setup
bun run dev                                    # engine API on http://127.0.0.1:8750 with all four template servers
python3 scripts/engine_sample.py source/engine/python/engine/tests/fixtures/projects/quickstart   # validate and plan a sample, no CLI
docker run --rm -p 8750:8750 ghcr.io/dryvcode/dryv-engine:main   # or the published image
docker build -f sdk/deploy/engine/Dockerfile -t dryv-engine .     # or build it
```

The engine and API need no database, account, key or token. Run them on your own machine; there is no public hosted engine, and you should not expose one publicly.

The pack and example checks in `sdk/scripts` (`test-pack.ts`, `check-examples.ts --verify-generated`, `test-core-journey.ts`) drive the starter CLI in `source/cli` by default. Point `DRYV_CLI` at another client (an entry point or an executable) to use that instead.

```bash
bun run dryvx plan --root source/engine/python/engine/tests/fixtures/projects/quickstart   # starts a temporary Engine if none runs
```

The documentation source is in [`docs/`](../README.md).
