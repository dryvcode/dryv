# Provenance

This package restores the public Dryv CLI as a clone-and-run starter for the open-source Engine. It is Apache-2.0, like the rest of this repository (see the root `LICENSE` and `NOTICE`), copyright 2026 Alidantech Org (https://alidantech.org). Dryv and Dryvcode remain product and trademark names; see `sdk/branding/TRADEMARKS.md`.

## Source

Copied (files only, no history) from the archive repository at commit `91a6d7135d89c7f77c577f0a80464f94d30de173`: `source/apps/cli` (CLI) and `source/apps/shared` (shared helpers, now `source/cli/shared`). The CLI was removed from this repository on 2026-11-29 (archive commit `3ecaca31`).

Where the Platform repository's vendored copy (`source/packages/dryv-cli`) had already removed the Engine key, these files were taken from that copy instead of the archive: `src/api/client.ts`, `src/api/session.ts`, `src/api/project-session.ts`, `src/ir/command.ts`, `src/authoring/ir-output.ts`, `src/workspace/checkpoint-explain.ts`, `src/guides/guides.ts`, and the test `tests/engine-no-key.test.ts`.

## Removed

- Platform sign-in and everything that talks to the Platform: `login`, `logout`, `whoami`, `engine login|logout|platform-login|platform-logout`, `src/api/platform-auth.ts`, `shared/platformAuth.ts`, `shared/platformEngineToken.ts`.
- Engine keys and tokens: `src/api/credentials.ts`, the `@napi-rs/keyring` dependency, every `Authorization` header and `api.auth` frame.
- Migrations (`migrate`, `src/migrations/`), the `capabilities` command, docs publishing contracts, `dryv docs search`.
- The registry and package client: `src/resources/registry.ts`, `src/resources/package.ts`, `src/resources/docs.ts`, `pack describe|explain`, and package pack sources (now rejected with a clear message).
- Developer extras: the `author` and `template-server` command groups and `src/developer/authors.ts`.
- Embedding as a library (`src/library.ts`), publishing (`bin`, build for npm, `publishConfig`, `files`).

## Changed

- Private package `@dryvcode/starter-cli`; started with `bun run dryvx <command>`; `#repo/source/apps/shared/*` imports became `#root/shared/*`.
- Default Engine is `http://127.0.0.1:8750` (it was a hosted Engine). A throwaway local Engine is started when nothing answers at that default (`src/engine/throwaway.ts`).
- API failures say which server answered and whether it looks like a Dryv Engine (`src/engine/probe.ts`).
- The pack catalogue is located from `DRYV_PACKS_REPO` or the project root and its parents, not from the current directory (`resolvePacksRepo`).
- Files reformatted with Biome to the repository style; tests for removed features deleted; `tests/starter.test.ts` added.
