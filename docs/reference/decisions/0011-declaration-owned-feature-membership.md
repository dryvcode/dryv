---
{
  id: DOC-REFERENCE-DECISIONS-0011-DECLARATION-OWNED-FEATURE-MEMBERSHIP,
  name: "0011: Declarations name their owner",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0011: Declarations name their owner

**Context.** Features listed their members (`Feature.schemas`, `Feature.operations`…), so two features could claim the same schema, and the conflict only surfaced at generation time. `Group.features` duplicated `Feature.group`. Features could also nest.

**Decision.**

- Every feature-ownable declaration (property, schema, expression, policy, failure, event, operation, workflow, view) has a **required `group`** and an **optional `feature`**. Expressions become declarations for this: `{group, feature?, description?, tags?, explanations?, value}` where `value` is the expression tree.
- When `feature` is set, the feature's `group` must equal the declaration's `group`. Validation rejects a mismatch.
- A declaration with no `feature` is owned directly by its group.
- Features are flat inside one group. `Feature.parent` is removed. Groups can still nest.
- Feature member lists and `Group.features` are removed. Membership is a **derived** reverse index.
- Surfaces and applications aren't feature-owned. They span features.
- Ownership isn't the same as use. Any declaration can `$ref` any other, across features and groups.

**Consequences.**

- Duplicate ownership is impossible to express.
- `scope: collects.feature` partitions only feature-owned subjects. Group-owned subjects are skipped, and the trace notes why. Packs that want them use `collects.group`.
- Authoring declares `feature=` or `group=` on each declaration, and the compiler emits both fields.
