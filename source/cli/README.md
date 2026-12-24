# Dryv starter CLI

A checkout-based command-line client for the open-source Dryv Engine, runnable on Node.js, Bun and Deno after setup. It is **not published**: you run it from a checkout of this repository. It talks only to the Engine API. It needs no account, login, key or token and never calls the Dryv Platform.

On POSIX, the workflow below detects supported installed tools and reuses successful
setup choices. To require a particular runtime and Python installer, use the explicit
setup commands below.

```bash
sh scripts/check.sh setup                        # once: detect available tools and cache successful choices
cp -r source/engine/python/engine/tests/fixtures/projects/quickstart /tmp/dryv-quickstart
git -C /tmp/dryv-quickstart init -q
git -C /tmp/dryv-quickstart add -A
sh scripts/check.sh --entry cli trust --root /tmp/dryv-quickstart --yes
sh scripts/check.sh --entry cli validate --root /tmp/dryv-quickstart
sh scripts/check.sh --entry cli plan --root /tmp/dryv-quickstart
sh scripts/check.sh --entry cli generate --dry-run --root /tmp/dryv-quickstart
```

The command calls itself `dryv` in its help and messages. Bun can run the source
entrypoint with `bun run dryvx <command>`. Portable setup builds the JavaScript
entrypoint for the runtime of your choice:

```bash
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3
node source/cli/dist/bin/dryv.js --help
# Or use Bun or Deno:
bun source/cli/dist/bin/dryv.js --help
deno run -A source/cli/dist/bin/dryv.js --help
```

Supported setup minimums: Node 22.18.0 with npm 10.9.3, Bun 1.4.2, Deno 2.5.6,
Python 3.11–3.14, pip 24.0, or uv 0.9.0. Choose independent `--runtime` and
`--python-manager` settings. See the [runtime setup guide](../../docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup)
for the full matrix, paths, permissions and proof commands.

On POSIX, `sh scripts/check.sh --entry cli <command>` runs with the cached or
detected runtime. `npm run dryvx -- <command>` and `bun run dryvx <command>` use
the same launcher. Export `DRYV_RUNTIME` to override its runtime selection.

Step-by-step: [docs/documentation/guides/operations/starter-cli.md](../../docs/documentation/guides/operations/starter-cli.md).

## Commands

`validate`, `plan`, `generate [--dry-run | --check] [--diff stat|names|full]`, `apply`, `undo`, `status`, `why <path>`, `explain change`, `build`, `init`, `configure`, `trust`, `doctor`, `clean`, `check`, `info`, `context`, `server`, `watch`, `ui`, `docs [topic]`, `ir` and the pack commands (`pack search | list | info | add | remove | update | validate | inspect | doctor | test | init`). Run `bun run dryvx --help`.

`init` creates or updates the root `.gitignore` to exclude `/<workspace.path>/staging/` (default `/dryv/staging/`), preserving existing rules. It also does this with `--no-docs`; `--dry-run` previews the ignore update without writing. This keeps temporary generation copies out of Git while file actions continue to format them.

For scripts and agents add `--json --no-input`. `generate --check` and `generate --dry-run` exit 2 when changes are pending.

## Output

`dryv` with no command shows a home screen with single-key actions. `diff` shows full highlighted diffs and `preview <file>` prints a highlighted file (`--full` for every line). `generate` prints a few summary lines; `-v` adds warnings, action commands and their output. `status` and `why` are short, with `why --verbose` for every detail.

The logo, animation, file links and prompts appear only on a terminal outside CI. `--plain` turns them off, `NO_COLOR` turns off color, and `--json` output is colored only on a terminal.

## The Engine

If `--api`, `DRYV_API_URL` and `servers.api` in `dryv.yaml` all say nothing, the CLI uses `http://127.0.0.1:8750`. When nothing answers there it starts a throwaway local Engine (using the setup environment, or `uv run dryv-api serve` for an unconfigured source checkout; no database, no key) and stops it when the command ends. A URL you set yourself is never replaced: if it does not answer, the command fails and says what answered (or that nothing did) and whether the server looks like a Dryv Engine. For repeated use start one yourself with `bun run dev:engine`.

## The pack catalogue

Official packs live under `packs/` in [the Dryv repository](https://github.com/dryvcode/dryv/tree/develop/packs). Set `DRYV_PACKS_REPO` to the checkout root. For an existing project, keep the source revision and pack layout in sync.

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

## Interrupted file apply

If the CLI stopped while writing managed files, stop any other generator for this project. Before starting another apply, run `undo --interrupted` at the same project root with the same local state. Recovery checks the pending journal, saved plan, last receipt and file digests. It restores the previous bytes only for files still matching the planned change. An intervening edit blocks the batch. Review the files, then preview generation again.

This command covers managed files in the latest incomplete batch. It leaves custom files and scaffolds alone. It cannot reverse external actions or recover deleted local state. Use ordinary `undo` for a completed apply.

## Inspect execution coverage

Use `dryv plan --coverage` to inspect planned production responsibilities without rendering, writing outputs or saving an apply plan. Add `--json` for delivery records grouped by source and application. Each record names required and excluded operations. The responsibilities carry owners, implementation modes, dependencies, symbols, guarantees, obligations and contract fingerprints. An empty production selection provides no proof of execution. A plan describes required verification. Only an independent verification run can establish that behavior passed.
