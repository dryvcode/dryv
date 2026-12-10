# Governance

Dryv is a small project with a simple model. This page says who decides and how, and it will change as the project grows.

## Roles

- **Maintainer.** Currently the project owner, Alidantech Org, acting through the maintainers listed in [CODEOWNERS](CODEOWNERS). Maintainers review and merge pull requests, triage issues, cut releases and keep the repository healthy. Releases are published only by maintainers, using the process in [`docs/contributing/releases.md`](../docs/contributing/releases.md).
- **Contributor.** Anyone who opens an issue, a pull request or a review comment. No special permission is needed.

## How decisions are made

- **Everyday changes** (fixes, tests, docs, small features) are decided in the pull request. One maintainer approval and passing checks are enough.
- **Larger changes** (a new contract, a change to the Runtime IR, a new template server, a new package, a breaking change) start as an issue that states the problem and the proposed design. Discussion is open. If it needs a lasting record, a decision record goes under `docs/design/decisions/`.
- We aim for consensus. When there is none, the maintainers decide, and the reasoning is written on the issue. While the project has a single maintainer, that maintainer has the final say.
- The version family is `v1alpha1` and evolves in place; changes to it are treated as larger changes.
- Product direction for the proprietary Dryv Platform (the published CLI, the VS Code extension and hosted services) is decided by Alidantech Org and is outside this process, though feedback is welcome.

## Becoming a maintainer

Maintainers are invited by the existing maintainers. We look for a sustained record of good contributions in this repository (reviewed and merged pull requests, helpful reviews and triage over several months), judgment that matches the architecture invariants in [AGENTS.md](../AGENTS.md), and behaviour in line with the [Code of Conduct](CODE_OF_CONDUCT.md). If you are interested, say so on an issue or write to the maintainers. A maintainer can step down at any time; maintainers who are inactive for a long period may be moved to emeritus status.

## License, trademarks and contributions

All contributions are accepted under [Apache-2.0](../LICENSE) with a [Developer Certificate of Origin](DCO) sign-off (see [CONTRIBUTING.md](../CONTRIBUTING.md)). The Dryv and Dryvcode names and logo are not licensed by Apache-2.0; see the [README](../README.md#license-and-trademarks). Changing this governance document is a larger change.
