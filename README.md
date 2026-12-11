# Dryvcode

Define software intent once. Dryv compiles Python or TypeScript declarations into canonical Runtime IR, then uses packs to plan and generate code deterministically.

```text
Author → Compiler → Runtime IR → Engine + template servers → Client applies output
```

This Apache-2.0 repository contains the Engine/API, author SDKs and compilers, four template servers, schemas, a starter CLI, and runnable examples. It works without a Platform account or checkout. The separately published Platform CLI, editors and hosted services have their own documentation; see [distribution](docs/documentation/reference/distribution.md).

## Clone and set up

The public repository is [github.com/dryvcode/dryv](https://github.com/dryvcode/dryv).
Use the HTTPS clone URL below; no GitHub account, SSH key, Platform login or
published Engine image is needed. These instructions start without a checkout.
Run them from a writable parent directory that does not already contain `dryv/`.
Installation needs internet access; OS package installation may ask for your password.

Choose one JavaScript runtime and one Python installer:

| Tool                  | Requirement                                                          | Installation                                                                     |
| --------------------- | -------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| Node.js + npm         | Node 22.18.0 or newer; npm 10.9.3 or newer. The recipes use Node 24. | [Node downloads](https://nodejs.org/en/download)                                 |
| Bun, instead of Node  | 1.4.2 or newer                                                       | [Bun installation](https://bun.sh/docs/installation)                             |
| Deno, instead of Node | 2.5.6 or newer                                                       | [Deno installation](https://docs.deno.com/runtime/getting_started/installation/) |
| CPython               | 3.11–3.14, with venv/ensurepip support                               | [Python downloads](https://www.python.org/downloads/)                            |
| pip                   | 24.0 or newer, installed inside the tool venv by setup               | Included with Python's ensurepip/venv support                                    |
| uv, instead of pip    | 0.9.0 or newer                                                       | [uv installation](https://docs.astral.sh/uv/getting-started/installation/)       |
| Git                   | Available on PATH                                                    | [Git downloads](https://git-scm.com/downloads/)                                  |

Only the selected JavaScript runtime is required. Node + pip generation needs
neither Bun nor uv. Setup installs Dryv's packages and renderers locally.

| Platform                      | Current verification                                                                          |
| ----------------------------- | --------------------------------------------------------------------------------------------- |
| Linux                         | Setup and generation verified; CI covers Node/Bun/Deno with Python 3.11–3.14.                 |
| macOS, Intel or Apple Silicon | Recipe below; native setup/generation has not yet been verified.                              |
| Native Windows / PowerShell   | Node.js and Python run natively; Dryv Node setup has the npm-shim limitation described below. |
| Windows with WSL (optional)   | Linux toolchain alternative; WSL itself has not been separately validated.                    |

### Linux: Ubuntu or Debian

For Ubuntu 24.04 / Debian 12 or another release providing Python 3.11–3.14,
this installs Git, Python's venv support and Node 24 using
[nvm's installer](https://github.com/nvm-sh/nvm#installing-and-updating).
Run in Bash. If the prerequisites are already installed at compatible versions,
skip to `git clone`.

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 python3-venv
export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.41.0/install.sh | bash
. "$NVM_DIR/nvm.sh"
nvm install 24
nvm use 24

git clone --branch main --single-branch https://github.com/dryvcode/dryv.git dryv
cd dryv
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3
node source/cli/dist/bin/dryv.js --help
```

On other Linux distributions, install the required Git, Node/npm and Python
venv/ensurepip packages using your distribution's instructions, then use the same
clone/setup commands. A distribution's default Node or Python package may be
outside the supported versions; setup checks versions before installation.

### macOS: Intel or Apple Silicon

If [Homebrew](https://brew.sh/) is not installed, install it first and follow its
printed shell setup instructions so `brew` is on PATH. Then run in Terminal:

```bash
brew install git node@24 python@3.14
export PATH="$(brew --prefix node@24)/bin:$(brew --prefix python@3.14)/bin:$PATH"

git clone --branch main --single-branch https://github.com/dryvcode/dryv.git dryv
cd dryv
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3.14
node source/cli/dist/bin/dryv.js --help
```

The [Node 24](https://formulae.brew.sh/formula/node@24) and
[Python 3.14](https://formulae.brew.sh/formula/python@3.14) formulas have explicit
versions. `brew --prefix` locates the installation without hard-coding an Intel
or Apple Silicon prefix. Homebrew may build from source where bottles are not
available. Alternatively, install Git, Node 24 and Python 3.14 from their official
installers, reopen Terminal, and run the clone/setup portion above; Homebrew is
optional. Native macOS validation is still pending, so this is an intended setup
recipe rather than a verified platform guarantee.

### Windows: native PowerShell

Windows can run Node.js, Python, venv and pip directly. **WSL is optional**;
it is not a requirement of Node.js or Python.

Install [Git](https://git-scm.com/downloads/), [Node.js 24 with npm](https://nodejs.org/en/download),
and CPython 3.14 with the `py` command using the
[Python Windows installation instructions](https://docs.python.org/3.14/using/windows.html).
Other versions must meet the requirements in the table above. Reopen PowerShell
or VS Code after installation so the new PATH is available. In a writable parent
directory, check your tools and clone the repository:

```powershell
git --version
node --version
npm.cmd --version
py -3.14 --version

git clone --branch main --single-branch https://github.com/dryvcode/dryv.git dryv
Set-Location dryv
$dryvPython = py -3.14 -c "import sys; print(sys.executable)"
if ($LASTEXITCODE -ne 0) { throw "Install CPython 3.14 before continuing." }
```

`npm.cmd` avoids PowerShell selecting `npm.ps1`, which can be blocked by the
script execution policy. The Python command above selects the actual interpreter
path, including paths containing spaces.

**Current Dryv limitation:** the Node setup implementation launches `npm` through
Node's process API without handling Windows command shims. On a standard Windows
Node installation this can fail before dependency installation, even when
`npm.cmd --version` works in PowerShell. Native Node setup therefore still needs
an implementation fix and Windows validation. The following is the native setup
entry point, not a verified working Windows installation recipe:

```powershell
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python "$dryvPython"
if ($LASTEXITCODE -ne 0) { throw "Dryv setup failed; inspect the diagnostic above." }
node source/cli/dist/bin/dryv.js --help
```

After successful setup, use `node source/cli/dist/bin/dryv.js <command>` directly.
The `.sh` launchers and their `npm run` wrappers require a POSIX shell; they are
not native PowerShell entry points. The default tool environment is `.dryv/venv`,
with its Python executable at `.dryv/venv/Scripts/python.exe`. Setup uses it
directly, so activating `Activate.ps1` or changing PowerShell's execution policy
is not required. A Windows checkout must have its own dependencies and virtual
environment; do not copy them from Linux, WSL or macOS.

#### Optional: Ubuntu in WSL

For a Linux toolchain on Windows, WSL is an alternative while native Dryv setup
is being completed.

On Windows 11 or a supported Windows 10 installation, open **PowerShell as
Administrator** and follow [Microsoft's WSL installation guide](https://learn.microsoft.com/en-us/windows/wsl/install):

```powershell
wsl --install -d Ubuntu
```

Restart if requested, open **Ubuntu**, and finish creating your Linux username
and password. Run the following in Ubuntu's Bash terminal, using Linux-installed
tools and a checkout in your Linux home directory:

```bash
cd ~
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 python3-venv
export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.41.0/install.sh | bash
. "$NVM_DIR/nvm.sh"
nvm install 24
nvm use 24

git clone --branch main --single-branch https://github.com/dryvcode/dryv.git dryv
cd dryv
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3
node source/cli/dist/bin/dryv.js --help
```

WSL runs the Linux toolchain; these Bash commands are not PowerShell commands.
Do not reuse Windows `node_modules` or virtual environments inside WSL.
WSL installation and native Windows/macOS execution are not covered by the
current Linux CI jobs.

## Defaults, runtime choice and virtual environments

The examples above explicitly select **Node + pip**. On Linux/macOS/WSL you can
instead let setup detect installed tools, from inside the checkout:

```bash
sh scripts/check.sh setup
sh scripts/check.sh --entry cli --help
```

On a fresh checkout it selects the first supported runtime in this order: Bun,
Node, Deno. It uses uv 0.9.0 or newer when available, otherwise venv + pip.
Successful preferences are cached in Git-ignored `.dryv/setup.json`, then checked
again on later launches. Explicit choices fail if unavailable; unavailable cached
tools fall back to available ones. The cache never skips installation or builds.

Choose the runtime and Python installer independently. After installing your
chosen tools, use one setup command from the checkout:

```bash
# Node + uv instead of pip
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager uv --python python3

# Bun + pip; uv is not required
bun source/sdk/commands/orchestrate.ts setup --runtime bun --python-manager pip --python python3

# Deno + pip; Node and Bun are not required
deno run -A source/sdk/commands/orchestrate.ts setup --runtime deno --python-manager pip --python python3
```

On macOS with the Homebrew recipe, use `--python python3.14` in these alternatives.
For any runtime, `--python-manager pip` selects Python venv + pip and
`--python-manager uv` selects uv. Install uv separately before selecting it.

Setup creates `.dryv/venv` using the selected Python installer, restores pip if
needed on the pip path, and installs Python packages inside that environment.
**Activation is not required** and system Python packages are not modified.
An existing venv is reused only when its Python major/minor version matches;
otherwise select a new directory with `--venv`:

```bash
node source/sdk/commands/orchestrate.ts setup --runtime node --python-manager pip --python python3 --venv ".dryv/tool environment"
```

Quote paths containing spaces. The default `.dryv/` directory, including the venv,
cache and machine-specific launch settings, is Git-ignored. A custom venv inside
the repository but outside `.dryv/` needs its own ignore rule. Project initialization
also adds its configured staging directory to `.gitignore`, preserving existing rules.

Rerun setup after moving the checkout or changing interpreters. Use
`--template-port-base <port>` to change the four renderer ports (default 8765–8768).
Direct commands locate the checkout from their own file; from another working
directory, give the setup/client file's quoted absolute path.

For shell launchers, `--runtime` on setup overrides exported `DRYV_RUNTIME`, then
the cached runtime, then detection. Direct setup uses its invoking runtime unless
`--runtime` overrides it. The Python installer is selected independently.
On POSIX, `npm run setup -- --runtime node --python-manager pip` is another way to
run setup; the npm script alone does not force Node when detection/cache selects Bun.
`npm run dryvx -- <command>` uses the same cached/detected launcher.

Use your selected client command for `init`, `trust`, `validate`, `plan` and `generate`:

| Runtime | Client command                                      |
| ------- | --------------------------------------------------- |
| Node.js | `node source/cli/dist/bin/dryv.js <command>`        |
| Bun     | `bun source/cli/dist/bin/dryv.js <command>`         |
| Deno    | `deno run -A source/cli/dist/bin/dryv.js <command>` |

After successful setup, the final command in each OS recipe displays the client's help. Continue with the
[starter CLI guide](docs/documentation/guides/operations/starter-cli.md) for trust,
a scratch generation project, previews and writes. With the default local Engine
configuration, the CLI starts a temporary Engine when none is running. An explicitly
configured Engine URL must already be serving an Engine. No hosted server or
published container is required for local generation.
The example runners, source development runner and contributor quality suite still
require Bun + uv. A pack's own commands may also require specific installed tools.

## Run an application with Bun + uv

These application runners require Bun + uv and a POSIX shell (Linux, macOS or
Ubuntu in WSL), even if you selected Node or Deno for generation setup. Run from
a Git checkout with Bun and uv installed:

```bash
bun run setup --runtime bun --python-manager uv
bun run example:todo
```

Open the printed address (Todo defaults to `http://127.0.0.1:8001`; set `PORT`
to override it). Visit `/docs` for the interactive API page. Press Ctrl+C to stop
the application. Initial dependency installation normally requires internet access.
During generation, the CLI starts a temporary Engine when using the default local
configuration and no Engine is running.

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
