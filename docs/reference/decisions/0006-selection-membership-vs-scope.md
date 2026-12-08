---
{
  id: DOC-REFERENCE-DECISIONS-0006-SELECTION-MEMBERSHIP-VS-SCOPE,
  name: "0006: Filters decide membership; scope decides cardinality",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/generation/packs/selection.py,
        ],
    },
}
---

# 0006: Filters decide membership; scope decides cardinality

**Context.** Earlier pack formats mixed querying, grouping and context shaping in one place, and grew toward a query language.

**Decision.**

- `filter` (`all`, `any`, `not` over `tags`, `role`, `facet`, `kind`) decides _which_ subjects participate. It isn't a query language: no IDs, paths, names or structural inspection.
- `scope` (`each`, `all`, `collects.feature`, `collects.group`) decides _how_ matches become invocations.
- Neither changes the context type. Context depends only on subject + scope.

**Consequences.** Grouping belongs in scope, never in filters. New classifiers or scopes must be proven by real packs first.
