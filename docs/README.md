---
{
  id: DOC-README,
  name: "Dryv docs",
  type: documentation,
  extra: { status: stable, updated: 2026-09-24 },
}
---

# Dryv docs

Documentation for Dryv, written for contributors and AI agents. User-facing documentation is published at https://docs.dryvcode.com.

## Map

| Folder                           | Holds                                                              | Read it when                                               |
| -------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------- |
| [guide](guide/README.md)         | Vision, architecture, glossary, concepts, systems                  | You're new, or you're changing a tier or system            |
| [reference](reference/README.md) | Normative specs (IR, packs, context, tracing) and decision records | You need exact shapes, rules, or the reasoning behind them |
| [agents](agents/README.md)       | Working rules for AI agents                                        | You're an agent. Also read the root `AGENTS.md`            |

## Repository information

- [Distribution](reference/distribution.md): what this repository publishes.
- [Changelog](CHANGELOG.md): release notes.
- [Contributing](../CONTRIBUTING.md), [governance](../.github/GOVERNANCE.md), and [support](../.github/SUPPORT.md).

## Reading order

1. Guide: vision, then architecture, then glossary.
2. Guide concepts, in pipeline order: authoring, Runtime IR, engine, templating, usage.
3. Reference and systems pages as your task needs them.

## Status

Every page opens with frontmatter:

```yaml
---
status: stable | draft | locked | implemented | research | superseded
updated: YYYY-MM-DD
code: [source/engine/python/engine/src/dryv/engine/modules/generation] # optional
---
```

| Status        | Meaning                                                |
| ------------- | ------------------------------------------------------ |
| `stable`      | Current and accurate explanation                       |
| `draft`       | Being designed; may change                             |
| `locked`      | Contract agreed; changing it needs a decision record   |
| `implemented` | Contract agreed and backed by code and tests at `code` |
| `research`    | Exploration only; not a commitment                     |
| `superseded`  | Replaced; links to its replacement                     |

## Checking docs

```bash
python3 scripts/check_docs.py
```

This validates frontmatter, relative links, and repository paths mentioned in backticks. It runs in CI only for `main` (pushes and pull requests into `main`), never on `develop`; see the CI section of the root [README](../README.md).

## Writing rules

- One topic per page, named by topic (not `part-1-5.md`).
- State the rule first. Put the reasoning in a decision record.
- Link to real files in `sdk/_examples/` instead of inlining large examples.
- Don't re-explain the three tiers; link to the architecture page.
