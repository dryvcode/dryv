---
{
  id: DOC-REFERENCE-DECISIONS-0009-CANONICAL-NAMING-DOMAINS,
  name: "0009: Four naming domains",
  type: documentation,
  extra: { status: implemented, updated: 2026-09-25 },
}
---

# 0009: Four naming domains

**Decision.** Dryv-owned keys use `lower_snake_case`. Dryv-owned fixed values use `lower-kebab-case`. User identifiers are preserved exactly. External tokens (`$ref`, `GET`, `application/json`, `Africa/Nairobi`) keep their standard spelling. Compilers normalise through explicit mapping, never a blind recursive case converter.

**Consequences.** Retired camelCase keys aren't aliases. See [spec/ir/naming](../ir/naming.md).
