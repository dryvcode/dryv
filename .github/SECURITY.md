# Security policy

## Reporting a vulnerability

Please **do not open a public issue, pull request or discussion** for a security problem.

Report it privately, either way:

1. Use GitHub's private vulnerability reporting: the repository's **Security** tab, **Report a vulnerability** (https://github.com/dryvcode/dryv/security/advisories/new). The maintainers must have this feature enabled for the repository.
2. Or email **contact@alidantech.org**.

Include what you found, the affected component and version or commit, steps to reproduce (a minimal project or request), and the impact you expect. Do not include real secrets or other people's data.

## What to expect

These are targets, not guarantees, for a small team:

| Step                                                       | Target                                        |
| ---------------------------------------------------------- | --------------------------------------------- |
| Acknowledgement that we received your report               | within 5 working days                         |
| First assessment (accepted, need more detail, or declined) | within 14 days                                |
| Fix or mitigation plan for an accepted report              | shared as soon as we have one                 |
| Public advisory and credit                                 | after a fix is released, coordinated with you |

We ask you to give us a reasonable time to fix a problem before you disclose it (90 days is the usual upper bound). We credit reporters in the advisory unless you prefer to stay anonymous. We do not run a bounty program.

## Supported versions

Dryv is pre-release: contracts are at `v1alpha1` and change in place.

| Version                               | Supported with security fixes |
| ------------------------------------- | ----------------------------- |
| The latest release (0.1.x) and `main` | Yes                           |
| Older releases                        | No: upgrade to the latest     |

## Scope

In scope: the Engine (`dryv`), the API (`dryv.api`), the authoring SDKs and compilers, the starter CLI in `source/cli`, the template servers, the schemas, the packs and the container recipes in this repository.

Out of scope for this repository: the published Platform `dryv` CLI, the VS Code extension, the website, accounts, the registry and hosting. They belong to the Dryv Platform; report those through the Platform's channel in [SUPPORT.md](SUPPORT.md) or to the same security address above.

Notes for deployers: the Engine API has no authentication by design. It runs on the user's machine (bound to `127.0.0.1` by default) or as an internal container that is never public. Never expose an Engine to a public network. See [`source/engine/python/api/README.md`](../source/engine/python/api/README.md).
