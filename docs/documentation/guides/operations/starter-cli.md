# Starter CLI: clone and start

The repository includes a small command-line client for the open-source Engine in [`source/cli`](../../../../source/cli/README.md). Setup detects available tools or uses your explicit choices. The contributor workflow uses Bun + uv; generation also supports Node.js, Deno and venv + pip as described below. It talks only to the Engine: **no keys, no login, no Platform**.

Dryv is created and maintained by [Alidantech Org](https://alidantech.org) and licensed under Apache-2.0 (see the root `LICENSE` and `NOTICE`).

## Runtime and Python setup

Generation uses a JavaScript client and Python Engine. Choose the JavaScript runtime
independently of the Python environment manager:

| Tool    | Supported setup requirement      | Purpose                                                 |
| ------- | -------------------------------- | ------------------------------------------------------- |
| Node.js | 22.18.0 or newer                 | Client, TypeScript compiler and JavaScript renderers    |
| npm     | 10.9.3 or newer                  | Dependency installation for Node setup                  |
| Bun     | 1.4.2 or newer                   | Alternative JavaScript runtime and dependency installer |
| Deno    | 2.5.6 or newer                   | Alternative JavaScript runtime and dependency installer |
| Python  | CPython 3.11, 3.12, 3.13 or 3.14 | Engine/API, Jinja and Python authoring                  |
| pip     | 24.0 or newer, inside a venv     | Standard Python setup; uv is not required               |
| uv      | 0.9.0 or newer, optional         | Alternative Python setup and contributor environments   |
| Git     | Available on PATH                | Project collection and pack checkout                    |

Local generation proofs used Node 22.18.0, Bun 1.4.2 and Deno 2.5.6 with Python
3.11.18, and Deno 2.5.6 with Python 3.14.10. The pip minimum was exercised with
pip 24.0 on Python 3.11; Python 3.14 used its bundled pip 26.0.1. Use a pip release
that supports your chosen Python. The uv setup path was exercised with uv 0.9.0.
CI defines the same workflow across all three runtimes and Python 3.11–3.14 on Linux.
Node's requirement is `>=22.18.0`, with no upper cap on patch, minor or major
versions. Setup reuses a compatible installed Node version. The generation matrix
retains the minimum-version checks and adds Node 24 and 26 with Python 3.14.

These are setup requirements, not a promise that every third-party pack action
supports every tool. The package declarations record the SDK's own requirements.
Node's TypeScript execution requires erasable syntax and resolvable imports;
Dryv does not rewrite project imports or implement tsconfig path aliases for Node.
Use explicit `.ts` imports or configured package imports for authored source modules.
Deno's normal TypeScript rules likewise apply.

From a fresh checkout, choose one path:

```bash
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3
bun source/sdk/commands/orchestrate.ts setup --runtime bun --python-manager uv --python python3
deno run -A source/sdk/commands/orchestrate.ts setup --runtime deno --python-manager pip --python python3
```

On POSIX, `sh scripts/check.sh setup` detects supported installed tools without
requiring Bun. The same launcher backs `bun run setup` and `npm run setup`.
Runtime selection is: explicit `--runtime`, exported `DRYV_RUNTIME`, cached choice,
then the first supported Bun, Node or Deno on PATH. Unsupported versions are skipped
during automatic detection; an unavailable explicit choice fails instead of silently
switching. Direct orchestrator invocation uses the invoking runtime unless overridden
by `--runtime`; `DRYV_RUNTIME` applies to the shell launchers.

Python setup reuses the cached installer when available, otherwise prefers uv

> =0.9.0 when installed and falls back to venv + pip. It searches for a supported
> cached Python interpreter, then `python3` (`python` on Windows), then `python`.
> `--python-manager` and `--python` override these choices independently.

A successful setup saves selections in ignored `.dryv/setup.json`. It rechecks
availability each time and still runs installation and builds. Delete this file
to forget preferences, or pass flags to replace them on the next successful setup.
Malformed caches are reported and ignored. Thus `npm run setup` alone can select
Bun + uv; use both flags to require Node + pip.

`--python` accepts a command on PATH or an interpreter path, including paths with
spaces when quoted. Use `python` instead of `python3` on Windows if that is the
installed command. Python's venv/ensurepip modules must be installed; on systems
that package them separately, install the corresponding OS packages first.

Setup locates the checkout from its own file, not the shell's working directory.
It installs JS workspace dependencies, builds the SDK/compiler/client/renderers,
and creates a tool environment at `.dryv/venv`. Pip is invoked as
`<venv-python> -m pip`; no system Python packages are modified. `--venv <directory>`
selects another virtual environment, independently of an application's environment.
If that directory is inside the checkout but outside `.dryv/`, add it to your Git
ignore rules; external tool environments need no repository ignore entry.
With uv, setup also synchronizes the existing per-package contributor environments.
The pip path installs runtime dependencies; the contributor test/lint suite still
uses the documented Bun/uv environments.

Local Python interpreter and template-server launch settings live in
`.dryv/runtime.json` and `.dryv/servers.json`, both Git-ignored. The API starts each renderer itself with the selected runtime; renderers use no ports. Rerun setup after relocating a checkout
or changing interpreters. Prefer a fresh checkout/dependency tree when changing JS
package managers: their node_modules layouts are not interchangeable.

Bun setup uses `bun.lock`. Node resolves package.json constraints without creating
a second repository lockfile; Deno keeps its generated lock in `.dryv/deno.lock`.
A pinned Dryv commit pins its source, not the complete npm/pip transitive dependency
resolution for these alternative setup paths.

Run the built client with the same runtime choice:

```bash
node source/cli/dist/bin/dryv.js validate --root /path/to/project
bun source/cli/dist/bin/dryv.js validate --root /path/to/project
deno run -A source/cli/dist/bin/dryv.js validate --root /path/to/project
```

The remaining generation examples use the default `bun run dryvx` prefix. Replace
that prefix with `node source/cli/dist/bin/dryv.js` or
`deno run -A source/cli/dist/bin/dryv.js` for your selected runtime, keeping all
arguments. The `bun run dev:*`, example and contributor runners still require
Bun + uv; choosing another generation runtime does not port those runners.

`-A` gives this trusted local development tool access to the filesystem,
environment, subprocesses and network. Deno users can instead grant the specific
permissions their projects need; subprocesses and project actions need their own
permissions. Setup-generated Deno renderer commands and compiler launches use
`-A`; subprocesses do not inherit a restricted CLI permission scope. These execute
trusted project code. Denied CLI permissions must be resolved explicitly. Do not substitute a
published Platform CLI: this starter client remains private and checkout-based.

On POSIX, `sh scripts/check.sh --entry cli <command>` uses the cached runtime;
`npm run dryvx -- <command>` and `bun run dryvx <command>` use that same launcher.
Export `DRYV_RUNTIME=node|bun|deno` to override the cached runtime for a command.

The selected project's own tool commands remain explicit. For example, a pack that
runs `bun` or `uv` still requires that executable even when the client uses Node.
Choose actions that run the tools you have installed. `DRYV_PROJECT_PYTHON` selects
an application's Python interpreter; `DRYV_ENGINE_PYTHON` overrides the tool venv's
Python selection for automatic Engine startup. The latter must name a venv Python
whose directory also contains the installed `dryv-api` executable.

A Python compiler installed beside the project interpreter (for example with
`uv add --dev dryv-compiler`) is used when its version matches, before any copy
on `PATH` or a download from the package index.

To run the generation compatibility journey after setup:

```bash
node source/sdk/tests/integration/runtime-compat.ts
bun source/sdk/tests/integration/runtime-compat.ts
deno run -A source/sdk/tests/integration/runtime-compat.ts
```

It starts an isolated Engine and checks IR, TypeScript and Python authoring,
validation, plans, previews, file formatting, applied output and repeat-generation
checks. Temporary projects include spaces in their paths and are removed afterwards.
The implementation has been exercised on Linux; native Windows and macOS execution
needs corresponding platform validation before claiming equivalent coverage.

## Default copy-paste path: Bun + uv

```bash
git clone https://github.com/dryvcode/dryv.git && cd dryv
bun run setup --runtime bun --python-manager uv # contributor toolchain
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

## Project initialization

`bun run dryvx init --yes --root <project>` creates `dryv.yaml` and adds
`/dryv/staging/` to the root `.gitignore`, preserving existing rules.
`--workspace-path tools/dryv` uses `/tools/dryv/staging/` instead. The ignore
update also runs with `--no-docs`; `--dry-run` previews it without writing.
Existing projects can add the rule manually; `init` refuses an existing `dryv.yaml`.

Staging holds temporary copies for file actions before generated changes are applied.
The ignore rule keeps these copies out of Git, including leftovers from a killed process.
Formatters must still accept the staged paths passed to them; tools configured to honor
Git ignore rules may need an explicit override. Ignoring staging does not provide rollback
if generation is interrupted while applying changes to real destinations.

## The Engine

- With no `--api`, no `DRYV_API_URL` and no `servers.api` (or `servers.api` equal to `http://127.0.0.1:8750`), the CLI uses `http://127.0.0.1:8750`.
- If nothing answers there, it starts a **temporary local Engine** (the environment selected by setup, or `uv run dryv-api serve` for an unconfigured source checkout; no database, no key) and stops it when the command ends. The first command in a session takes a few seconds longer for that.
- For a long-running Engine use `bun run dev:engine` (`bun run dev` adds the template servers).
- Your own Engine: `--api <url>` or `DRYV_API_URL=<url>`. A URL you set is **never replaced**: if it does not answer, the command stops and tells you.

## Writing files, and one Engine at a time

- With `--no-input`, `generate` only previews and reports `not-applied`. Add `--yes` to write files: `bun run dryvx generate --yes --no-input --root <project>`.
- While a run is in progress and stderr is a terminal, the CLI shows a live `received N artifacts` counter as the Engine streams each file. Streamed diagnostics appear on separate lines. Files are written only after the whole set has arrived, because the conflict check and the removal of stale files need every artifact; a run that is blocked by a conflict therefore writes nothing.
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

## Starting a project-owned implementation

A template ending in `.sf` before its renderer extension offers a starter.
Run `dryv generate --dry-run` to find the exact output path. For example,
`dryv generate --starter checks/adapter_lookup.rs --yes` requests one creation.
Dryv publishes the new file exclusively. If you already wrote it, Dryv preserves
your version. Deleting a starter never requests another creation.

Ordinary generation updates managed interfaces and saves proposals separately
in the project's client state under `proposals/`. The CLI prints the location.
Compare the proposal with your implementation and review the delivery contract
for semantic changes. A saved plan covers managed changes only. Use a separate
explicit starter request after applying a plan. Undo and recovery leave transferred
files in place. A complete run reports retired paths, while a partial run keeps
registrations for omitted packs. Preserve that state when moving the project.

Never convert an existing implementation path into managed output. Choose a fresh
destination and review any retired code and independent tests manually. Use staged
file actions for generated formatting. Keep directory-wide final actions away
from handwritten code. Only run trusted actions, which execute with your permissions.

A generated starter may deliberately return a missing-implementation error.
Successful generation says nothing about whether the implementation satisfies
the contract. Run the separately reviewed compatibility and behavior checks.

Each proposal registration includes its latest text and trace. On a change,
inspect `difference.proposal` for the previous and current declarations and
`difference.contracts` for changed responsibility and semantic fact digests.
For a production application, match the stable responsibility IDs in the
trace to the generated delivery inventory. Review the actual interface
and run its checks even when the proposed source text stays identical.
A full generation can report a possible new location for an orphan when
the same responsibility appears in another pack. Review the binding and
rerun verification before using it. The CLI never moves a function body or
transfers a previous verification result.
