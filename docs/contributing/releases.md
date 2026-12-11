# Publishing setup

What GitHub needs before the release workflows can publish. Set it up once.

## 1. Environment: `publish`

In **Settings → Environments → New environment**, create an environment named `publish`. The name must be exact, because [`release.yml`](../../.github/workflows/release.yml) refers to it.

Only tag builds use this environment. Builds on `main` and pull requests don't, so they never see the secrets.

Recommended protection rules:

- **Deployment branches and tags:** "Selected branches and tags", with these rules:
  - branch `main`
  - tags `author-*` and `compiler-*`

  `author-*` and `compiler-*` cover every language, for example `author-ts-v*` and `compiler-py-v*`, so a new author or compiler needs no new rule. The `engine-v*` image tags don't use this environment.

- **Required reviewers** (optional): each release then waits for your approval before it publishes.

## 2. Secrets in the `publish` environment

Add these under **Settings → Environments → publish → Environment secrets**.

| Secret      | Used for                                 | How to get it                                                                                                                              |
| ----------- | ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `NPM_TOKEN` | `@dryvcode/author`, `@dryvcode/compiler` | npmjs.com → Access Tokens → **Granular** token with _Read and write_ on the `@dryvcode` scope. The `dryvcode` npm organisation must exist. |

PyPI uses **trusted publishing** first (see step 3), so no secret is needed.

| Secret                           | Used for                       | How to get it                                                                           |
| -------------------------------- | ------------------------------ | --------------------------------------------------------------------------------------- |
| `PYPI_TOKEN` (optional fallback) | `dryv-author`, `dryv-compiler` | pypi.org → Account settings → API tokens. It's used only when trusted publishing fails. |

The engine image needs no secret. It publishes to GHCR with the built-in `GITHUB_TOKEN`.

## 3. PyPI trusted publishers

On pypi.org, go to **Your account → Publishing → Add a new pending publisher**. Add one publisher for each project:

| PyPI project    | Owner      | Repository | Workflow      | Environment |
| --------------- | ---------- | ---------- | ------------- | ----------- |
| `dryv-author`   | `dryvcode` | `dryv`     | `release.yml` | `publish`   |
| `dryv-compiler` | `dryvcode` | `dryv`     | `release.yml` | `publish`   |

## 4. Variables

No variables are required for publishing. Pack/example checks use the included starter CLI by default; the optional `DRYV_CLI` repository variable selects another installed executable.

## 5. Releasing

Each package is released by its own tag. The tag's version must match the package's version, or the job fails before it publishes. Push tags from `main`, releasing the authors first:

| Tag                  | Publishes                                          | Registry                                                              |
| -------------------- | -------------------------------------------------- | --------------------------------------------------------------------- |
| `author-ts-v0.1.0`   | `@dryvcode/author`                                 | npm                                                                   |
| `author-py-v0.1.0`   | `dryv-author`                                      | PyPI                                                                  |
| `compiler-ts-v0.1.0` | `@dryvcode/compiler`                               | npm                                                                   |
| `compiler-py-v0.1.0` | `dryv-compiler`                                    | PyPI                                                                  |
| `engine-v0.1.0`      | `ghcr.io/dryvcode/dryv-engine:0.1.0` and `:latest` | GHCR ([`engine-image.yml`](../../.github/workflows/engine-image.yml)) |

```bash
git checkout main && git pull
git tag author-ts-v0.1.0 && git push origin author-ts-v0.1.0
```

Publishing workflows fetch `origin/main` and reject a release commit that is not already on its history. Manual Engine-image runs must select `main` or a supported release tag; dispatching from `develop` cannot publish. Branch filters remain restricted to `main`.

The npm jobs use `bun pm pack` to convert workspace dependencies to registry versions. They install the resulting tarballs into a fresh npm consumer, then publish that exact tested tarball. The Python jobs install explicit local wheel paths in an isolated environment and import the selected package; compiler checks also run `dryv-py --help`. Registry access is permitted for third-party Python dependencies, not as a substitute for the built Dryv distributions.

Each successful release also creates a GitHub Release with the built files.

**Push at most three tags per `git push`.** GitHub creates no workflow events when more than three tags are pushed at once, so nothing is released. If that happens, start the release on the existing tag instead:

```bash
gh workflow run release.yml --ref author-py-v0.1.0        # packages
gh workflow run engine-image.yml --ref engine-v0.1.0      # engine image
```

## Checklist

- [ ] Environment `publish` created, with tag rules
- [ ] `NPM_TOKEN` added to `publish`
- [ ] PyPI pending publishers for `dryv-author` and `dryv-compiler`, environment `publish` (`PYPI_TOKEN` optional fallback)
- [ ] npm organisation `dryvcode` exists

## Images

The engine image also publishes `:main` on every merge to `main`. It is the only image this repository publishes. Run it locally; there is no public hosted engine (see [DISTRIBUTION.md](../documentation/reference/distribution.md)). The Engine image bundles Jinja and Handlebars. Standalone template-server image recipes and the optional Compose stack are no longer maintained here.

## Packs

Published packs live in the separate `dryvcode/packs` repository, which publishes them to https://packs.dryvcode.com. Nothing in this repository publishes packs, so it needs no storage secrets. Pack sources and fixtures under `examples/packs` are checked by [`packs.yml`](../../.github/workflows/packs.yml).
