# Changelog

## Unreleased

### Changed

- Raised security minimums to aiohttp 3.14.4, certifi 2026.10.19, multidict 6.9.1 and pytest 9.0.3, and updated the JavaScript template servers to Fastify 5.12.6, Handlebars 4.7.10 and ws 8.23.0. Refreshed locked dependencies; Store and the Backend pack fixture now accept pytest 9.
- Serialized CI install-time builds and stopped the Engine smoke's development server before uv cache cleanup, preventing concurrent compiler output races and cache-lock timeouts.

- Reorganized verified product documentation separately from contributor rules and design history. Added an explicit documentation catalog, source-backed snippets, Markdown AST validation, and scoped approval/evidence rules. Todo/Store and Backend/Web are the public teaching surface.
- Removed ignored Platform task workspace settings and registry contracts from public Engine Usage and JSON schemas. A `tasks` property is now rejected as an extra Usage field; remove it from `dryv.yaml`. Local task configuration stays ignored and is not a contributor prerequisite.

- Fixed release packaging to test and publish the same npm tarballs with resolved workspace dependencies, and test explicit Python wheels. Publishing now requires a supported ref whose commit is on `main`. CI covers starter CLI tests and Python consumer runtime proofs; pack generation uses the included CLI by default, with complete Python setup and no Dart/Flutter installation. Issue and support guidance distinguishes the starter CLI from Platform products.

- Reduced public branding to shared SVGs, two documentation previews and the organization avatar. Website icons, favicon and social-card sources/exports now live in Platform, which regenerates and synchronizes its own served assets.

- Moved branding to `assets/branding/`, the Engine image recipe to `deploy/engine/`, and pack/example tooling into `source/sdk/`. Removed the duplicate dev runner, optional Compose stack and standalone renderer image recipes. The Core journey is available through `bun run test:core-journey`.

- Repository tooling now lives under `source/sdk/`, with tests in `source/sdk/tests/` and four shell launchers in `scripts/`. Removed the sample API client and the test that enforced fixed example folder counts. Documentation checks validate links and repository paths without requiring frontmatter.

- The Engine needs no keys, tokens or database. It keeps sessions in memory and applies process-wide generation limits. The pack registry and the knowledge base (vocabulary, docs) are served by the Dryv Platform API, not by the Engine.
- Pack and application checks use the included starter CLI. Runnable examples are generated and tested; successful skipping is not a substitute for their end-to-end proof.
- The whole repository is now licensed under the Apache License 2.0. You may use and modify Dryv freely; keep the `LICENSE` and `NOTICE` files and mark files you changed.

### Added

- Contributor documentation: `CONTRIBUTING.md`, `.github/CODE_OF_CONDUCT.md`, `.github/SECURITY.md`, `.github/GOVERNANCE.md`, `.github/SUPPORT.md`, `.github/CODEOWNERS`, a DCO sign-off requirement, issue forms and a pull request template, and a `ci.yml` workflow that needs no CLI and no hosted service.
- `source/engine/python/engine/tests/fixtures/projects/quickstart`: a sample project for Engine validation and planning.
- `LICENSE` and `NOTICE` ship in every published package; every manifest declares Apache-2.0.

## 0.1.0

Historical release notes from before the repository split. Platform CLI and hosted pack entries below describe that separately owned release history, not this checkout's current inventory. The authors and compilers were published at 0.1.0 on npm and PyPI.

### Author and compile

- **TypeScript author** (`@dryvcode/author`) and **Python author** (`dryv-author`): describe schemas, operations, events, failures, policies, workflows, views and themes once. Both compile to the same canonical Runtime IR.
- **Compilers** (`@dryvcode/compiler` as `dryv-ts`, `dryv-compiler` as `dryv-py`) with a stable protocol and author compatibility ranges (`>=0.1.0,<0.2`).
- Operation **query scope**: bind a persisted field to a trusted policy value.

### CLI (`@dryvcode/cli`)

- `dryv init` writes `dryv.yaml` plus `dryv/README.md` and an `AGENTS.md` block for agents. `dryv docs [topic]` carries built-in guides (workflow, dryv-yaml, pack-yaml, authoring, errors, agents), and `dryv docs search` queries the knowledge base.
- `validate`, `plan`, `generate` (`--dry-run`, `--check`), `apply`, `undo`, `status`, `why`, `explain change`, with managed-file drift detection and explicit conflict resolution.
- `dryv pack search / list / info / describe / explain / add / remove / update`, reading the pack registry and falling back to the public pack index, then a local checkout.
- `dryv context list|show` discovers the template context vocabulary; `dryv pack|author|template-server init/inspect/validate/doctor/test` build plugins.
- `--json --no-input` on every command, stable result codes, workspace trust, `login`/`logout` with the OS credential store, `dryv clean`, `dryv doctor`, `dryv ui`.

### Engine and API (`ghcr.io/dryvcode/dryv-engine`)

- Deterministic planning and rendering through Jinja, Handlebars, Liquid and Mustache template servers.
- `/health` endpoint, `traceparent` and `X-Request-Id` on every response.

### Packs

- 90+ published packs (NestJS, TypeORM, Mongoose, Zod, Joi, class-validator, FastAPI, Next.js, Flutter, Dart and many more), each with a README and a browsable file tree.
- Publishing to the public bucket: one bundle per pack, a public index, and per-file objects for the viewer. Git holds the history; `dryv pack add` pins the published commit.

### CLI, VS Code extension and website

- These ship with the Dryv Platform and are released and documented from the Platform repository; see https://docs.dryvcode.com.

### Release engineering

- Tags `author-ts-v`, `author-py-v`, `compiler-ts-v`, `compiler-py-v` and `engine-v` publish to npm, PyPI and GHCR, and create a GitHub Release each. `bun run release 0.1.0` checks versions and tags in batches of three. CLI, VS Code extension, site and server deploys are released from the Platform repository.
