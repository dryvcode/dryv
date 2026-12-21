# 0006: Filters decide membership; scope decides cardinality

**Context.** Earlier pack formats mixed querying, grouping and context shaping in one place, and grew toward a query language.

**Decision.**

- `filter` (`all`, `any`, `not` over `tags`, `role`, `facet`, `kind`) decides _which_ subjects participate. It isn't a query language: no IDs, paths, names or structural inspection.
- `scope` (`each`, `all`, `collects.feature`, `collects.group`) decides _how_ matches become invocations.
- Neither changes the context type. Context depends only on subject + scope.

**Project usage.** A pack manifest never names a project's declarations. The project's own `dryv.yaml` may narrow one activation with `select` (`role`, `facet`, `tags`, or `group` when no classifier fits) or `exclude` (the same keys); see [usage configuration](../../documentation/reference/configuration/usage.md#narrowing-what-a-pack-takes).

**Consequences.** Grouping belongs in scope, never in filters. New classifiers or scopes must be proven by real packs first.
