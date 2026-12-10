# Starter CLI: clone and start

The repository includes a small command-line client for the open-source Engine in [`source/cli`](../../../../source/cli/README.md). You clone the repository and run it with `bun run dryvx <command>`. It talks only to the Engine: **no keys, no login, no Platform**.

Dryv is created and maintained by [Alidantech Org](https://alidantech.org) and licensed under Apache-2.0 (see the root `LICENSE` and `NOTICE`).

## Prerequisites

- [Bun](https://bun.sh) 1.4.2 (the version in `package.json`).
- [uv](https://docs.astral.sh/uv/), which installs Python 3.11 or newer (the Engine's `requires-python`) for you.
- git.

## Copy-paste path

```bash
git clone https://github.com/dryvcode/dryv.git && cd dryv
bun run setup                       # bun install, then uv sync in every Python project
bun run dryvx --help                # every command
```

Try the loop on a scratch copy of a small sample project (a Runtime IR file and one pack), so nothing is written into the repository. The CLI reads a project through git, so the copy must be a git repository:

```bash
cp -r source/engine/python/engine/tests/fixtures/projects/quickstart /tmp/dryv-quickstart
git -C /tmp/dryv-quickstart init -q && git -C /tmp/dryv-quickstart add -A
bun run dryvx trust --yes --root /tmp/dryv-quickstart            # once per project: allow local execution
bun run dryvx validate --root /tmp/dryv-quickstart              # are the inputs valid?
bun run dryvx plan --root /tmp/dryv-quickstart                   # what would be generated? writes no project files
bun run dryvx generate --dry-run --root /tmp/dryv-quickstart     # the exact changes; writes nothing
bun run dryvx generate --yes --root /tmp/dryv-quickstart         # writes generated/account.txt and generated/user.txt
```

For complete applications authored in TypeScript and Python, run `bun run example:todo` or `bun run example:store` (see [the examples](../../../../examples/README.md)).

`generate --dry-run` and `generate --check` exit with code 2 when changes are pending; that is a result, not a failure. For scripts and agents add `--json --no-input`.

`trust` records, outside the project, that you allow Dryv to run what a project declares (builds, commands). Trust a project only after you have read its `dryv.yaml`.

## The Engine

- With no `--api`, no `DRYV_API_URL` and no `servers.api` (or `servers.api` equal to `http://127.0.0.1:8750`), the CLI uses `http://127.0.0.1:8750`.
- If nothing answers there, it starts a **temporary local Engine** (`uv run dryv-api serve`; no database, no key) and stops it when the command ends. The first command in a session takes a few seconds longer for that.
- For a long-running Engine use `bun run dev:engine` (`bun run dev` adds the template servers).
- Your own Engine: `--api <url>` or `DRYV_API_URL=<url>`. A URL you set is **never replaced**: if it does not answer, the command stops and tells you.

## Writing files, and one Engine at a time

- With `--no-input`, `generate` only previews and reports `not-applied`. Add `--yes` to write files: `bun run dryvx generate --yes --no-input --root <project>`.
- While a run is in progress and stderr is a terminal, the CLI shows a live `received N artifacts` counter as the Engine streams each file. Files are written only after the whole set has arrived, because the conflict check and the removal of stale files need every artifact; a run that is blocked by a conflict therefore writes nothing.
- An Engine handles one long request at a time, so concurrent plans on one Engine queue up. A second command that finds a listening but busy Engine waits (up to `DRYV_ENGINE_WAIT_SECONDS`, default 300) and then says the Engine is busy; it never starts a second Engine on the same port. To run two things at once, start another Engine on another port and pass `--api`:

```bash
cd source/engine/python/api && uv run dryv-api serve --port 8751     # in another terminal
bun run dryvx plan --api http://127.0.0.1:8751 --root <project>
```

## Packs

`pack search`, `list`, `info` and `add` read a packs checkout: a folder that contains `packs/<layout>/<purpose>/<pack>/dryv.pack.yaml`.

1. `DRYV_PACKS_REPO=/path/to/packs-checkout`, when set.
2. Otherwise the project root (`--root`) if it is itself such a checkout, or a sibling folder named `packs` next to it. Parent directories are not searched.

The catalogue pins no ref, so `pack add` needs `--ref <commit-or-tag>` when `dryv.yaml` has no pack source yet. Project packs (`sources.packs.<name>.path`) and Git pack sources in `dryv.yaml` need no catalogue.

## Common errors

| Message                                                                        | Meaning and fix                                                                                                                                                                                                                                                                                               |
| ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DRYV_TRUST_REQUIRED`                                                          | The project is not trusted yet. Read its `dryv.yaml`, then run `bun run dryvx trust --yes --root <project>`.                                                                                                                                                                                                  |
| `… answered HTTP 429 but does not look like a Dryv Engine …`                   | Something else owns that URL (or an old, unrelated server). Stop it, or point `--api` / `DRYV_API_URL` at a real Engine.                                                                                                                                                                                      |
| `… answered and looks like a Dryv Engine (version …)` after an error           | The Engine is fine; the message after it is its own diagnostic.                                                                                                                                                                                                                                               |
| `nothing answered at … This URL was set by you, so no local Engine is started` | You named an Engine that is not running. Start it (`bun run dev:engine`) or fix the URL.                                                                                                                                                                                                                      |
| `… stream closed before completion (code 1009)`                                | The Engine refused a message as too large. A big project sends its previous generation evidence back with the next request, which can exceed the Engine's 64 MiB default. The temporary Engine allows 1024 MiB; for your own, start it with `DRYV_API_MAX_REQUEST_SIZE_MB=1024` (or `--max-request-size-mb`). |
| `The temporary Engine did not start …` followed by its output                  | Run `bun run setup`, or read the output shown (for example a busy port).                                                                                                                                                                                                                                      |
| `No packs checkout found from …`                                               | Set `DRYV_PACKS_REPO`, or put a `packs` checkout next to the project; the message lists where it looked.                                                                                                                                                                                                      |
| `dryv.yaml has no pack source … pass --ref`                                    | Give `pack add` a `--ref <commit-or-tag>`.                                                                                                                                                                                                                                                                    |

## What it does not do

It is not the Platform and does not call it: no sign-in, no registry or package download, no migrations, no docs publishing, no author or template-server scaffolding. It is **not published** (a private package in this repository) and is **not the official `dryv` command**: the command only calls itself `dryv` in its help. Package pack sources are rejected; use a local path or a Git source.

How it differs from the Platform CLI: the Platform CLI is a separate, published product that signs in to the Platform and may use hosted services. This one is the open-source repository's own client for working with this Engine, started from a clone. See the [starter CLI README](../../../../source/cli/README.md) for its supported commands.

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
