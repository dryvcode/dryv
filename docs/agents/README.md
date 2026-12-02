---
{
  id: DOC-AGENTS-README,
  name: "Agent guides",
  type: documentation,
  extra: { status: stable, updated: 2026-09-25 },
}
---

# Agent guides

Start with the root [`AGENTS.md`](../../AGENTS.md), which holds the non-negotiable rules. These pages add detail:

| Page                                  | Use it when                                                            |
| ------------------------------------- | ---------------------------------------------------------------------- |
| [cheatsheet](cheatsheet.md)           | You need a one-page picture of documents, systems and where code lives |
| [typed-contracts](typed-contracts.md) | You're adding or changing any Python or TypeScript boundary            |

## Before changing code

1. Decide which system owns the behaviour ([systems](../guide/systems/README.md)).
2. Read the relevant [reference](../reference/README.md) page and its `code` paths.
3. Read the package's README and tests.
4. Keep generated paths and pack choices out of Authoring, framework syntax out of the IR, and renderer syntax inside Template Servers.
5. Update the spec in the same change as the code, then run `python3 scripts/check_docs.py`.
