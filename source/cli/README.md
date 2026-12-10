# Dryv starter CLI

A clone-and-run command-line client for the open-source Dryv Engine. It is **not published**: you run it from a checkout of this repository. It talks only to the Engine API. It needs no account, login, key or token and never calls the Dryv Platform.

```bash
bun run setup                                    # once: install dependencies and Python environments
cp -r source/engine/python/engine/tests/fixtures/projects/quickstart /tmp/dryv-quickstart
git -C /tmp/dryv-quickstart init -q
git -C /tmp/dryv-quickstart add -A
bun run dryvx trust --root /tmp/dryv-quickstart --yes
bun run dryvx validate --root /tmp/dryv-quickstart
bun run dryvx plan --root /tmp/dryv-quickstart
bun run dryvx generate --dry-run --root /tmp/dryv-quickstart
```

The command calls itself `dryv` in its help and messages; `bun run dryvx <command>` is how you start it from this repository.

Step-by-step: [docs/documentation/guides/operations/starter-cli.md](../../docs/documentation/guides/operations/starter-cli.md).

## Commands

`validate`, `plan`, `generate [--dry-run | --check] [--diff stat|names|full]`, `apply`, `undo`, `status`, `why <path>`, `explain change`, `build`, `init`, `configure`, `trust`, `doctor`, `clean`, `check`, `info`, `context`, `server`, `watch`, `ui`, `docs [topic]`, `ir` and the pack commands (`pack search | list | info | add | remove | update | validate | inspect | doctor | test | init`). Run `bun run dryvx --help`.

For scripts and agents add `--json --no-input`. `generate --check` and `generate --dry-run` exit 2 when changes are pending.

## The Engine

If `--api`, `DRYV_API_URL` and `servers.api` in `dryv.yaml` all say nothing, the CLI uses `http://127.0.0.1:8750`. When nothing answers there it starts a throwaway local Engine (`uv run dryv-api serve`, no database, no key) and stops it when the command ends. A URL you set yourself is never replaced: if it does not answer, the command fails and says what answered (or that nothing did) and whether the server looks like a Dryv Engine. For repeated use start one yourself with `bun run dev:engine`.

## The pack catalogue

`pack search`, `list`, `info` and `add` read a packs checkout: a folder that contains `packs/<layout>/<purpose>/<pack>/dryv.pack.yaml`. It is found from `DRYV_PACKS_REPO` when set, otherwise the project root (`--root`) when it is itself a packs checkout, or a sibling folder named `packs` next to it. Parent directories are not searched. The shell's current directory matters only as the default for `--root`. The catalogue pins no ref: `pack add` needs `--ref <commit-or-tag>` when `dryv.yaml` has no pack source yet.

## Local storage

The starter CLI keeps its cache and bookkeeping outside the project, under the name `dryvx`:

| OS      | Cache                                              | State and workspace trust                                |
| ------- | -------------------------------------------------- | -------------------------------------------------------- |
| Linux   | `$XDG_CACHE_HOME/dryvx` (default `~/.cache/dryvx`) | `$XDG_STATE_HOME/dryvx` (default `~/.local/state/dryvx`) |
| macOS   | `~/Library/Caches/dryvx`                           | `~/Library/Application Support/dryvx`                    |
| Windows | `%LOCALAPPDATA%/dryvx/Cache`                       | `%LOCALAPPDATA%/dryvx/State`                             |

State includes project receipts, plans, journals, logs, local checkpoints, and trust records. Checkpoints explicitly configured with `storage: repository` stay in the project so they can be committed.

`DRYV_HOME` sets a custom base containing `cache/` and `state/`. `DRYV_STATE_HOME` overrides the state directory independently and takes precedence over `DRYV_HOME` for state, including trust records. Blank overrides are ignored; relative paths resolve against the working directory. Tests use temporary storage.

Existing `dryv` storage and trust approvals are not imported automatically. Existing project-root `cache/` and `state/` folders are left intact. With the default settings, new CLI bookkeeping goes to the OS folders above.

## Development

```bash
bun run source cli typecheck
bun run source cli test
```

Tests follow their owning domains under `tests/`: workspace, API, authoring, resources, environment, Engine, guides and CLI presentation. `tests/architecture/` checks Platform separation; `tests/integration/quickstart.test.ts` runs the real quickstart (it needs `uv`). Immutable inputs live in `tests/fixtures/`; suite-owned temporary directory helpers live in `tests/support/`.
