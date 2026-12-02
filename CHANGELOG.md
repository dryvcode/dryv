# Changelog

## Unreleased

### Changed
- The pack and example checks that run `dryv generate` skip cleanly (exit 0) when no CLI is found; `DRYV_REQUIRE_CLI=1` makes that a failure.
- The whole repository is now licensed under the Apache License 2.0. You may use and modify Dryv freely; keep the `LICENSE` and `NOTICE` files and mark files you changed.

### Added
- Contributor documentation: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `GOVERNANCE.md`, `SUPPORT.md`, `CODEOWNERS`, a DCO sign-off requirement, issue forms and a pull request template, and a `ci.yml` workflow that needs no CLI and no hosted service.
- `sdk/_examples/projects/quickstart` and `scripts/engine_sample.py`: validate and plan a sample project through the Engine API without a CLI.
- `LICENSE` and `NOTICE` ship in every published package; every manifest declares Apache-2.0.
- Optional `tasks:` block in the `dryv.yaml` schema and usage contract (task workspace folder, `idPrefix`, `documents`, `identity`, `quality`, `organization`, `tracking`, `sync`, `git.track`), and `dryv.task.schema.json` with a typed `TaskRegistry` contract for the `dryv.task.yaml` registry.

## 0.1.0

The first public release of Dryvcode. Every package, image and extension is versioned 0.1.0, and each has a tag and a GitHub Release.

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
- **Postgres-only storage** in named schemas (`meta`, `auth`, `usage`, `registry`, `knowledge`): API keys with rate limits, a request usage log with W3C trace and span ids, the pack registry, and a seeded knowledge base (vocabulary, docs manifest, guides, error codes) served under `/v1/knowledge`.
- Pack registry endpoints under `/v1/registry`: public reads; key-protected publish, rename, retire and restore. Packs are retired, never deleted.
- `/health` endpoint, `traceparent` and `X-Request-Id` on every response.

### Packs
- 90+ published packs (NestJS, TypeORM, Mongoose, Zod, Joi, class-validator, FastAPI, Next.js, Flutter, Dart and many more), each with a README and a browsable file tree.
- Publishing to the public bucket: one bundle per pack, a public index, and per-file objects for the viewer. Git holds the history; `dryv pack add` pins the published commit.

### CLI, VS Code extension and website
- These ship with the Dryv Platform and are released and documented from the Platform repository; see https://docs.dryvcode.com.

### Release engineering
- Tags `author-ts-v`, `author-py-v`, `compiler-ts-v`, `compiler-py-v` and `engine-v` publish to npm, PyPI and GHCR, and create a GitHub Release each. `bun run release 0.1.0` checks versions and tags in batches of three. CLI, VS Code extension, site and server deploys are released from the Platform repository.
