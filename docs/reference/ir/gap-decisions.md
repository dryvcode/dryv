---
{
  id: DOC-REFERENCE-IR-GAP-DECISIONS,
  name: "Engine gaps: findings and decisions needed",
  type: documentation,
  extra:
    { status: draft, updated: 2026-12-04, code: [source/plugins/authoring] },
}
---

# Engine gaps: findings and decisions needed

What was checked while closing the Engine and authoring gaps, what was fixed, and the surfaces that need an owner decision before anything is built. Names in examples are neutral.

## Batch 1

| Item                                     | Finding                                                                                                                                                                                                                                                                                 | Status                                    |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| `.indexes(...)` replaced earlier indexes | Reproduced in the TypeScript author: `storage("t").unique("email").indexes({...})` dropped the unique key. `noOverlap` and `references` are constraints, a separate list that `indexes` never touched, so only `index` and `unique` were affected. The Python author already appended.  | Fixed, test `storage-hints.test.ts`       |
| `json` string fields                     | The claim that generation fails did not reproduce. A `property.string.json()` field plans and generates through the typeorm (`text`), class-validator (`IsJSON`), zod and dart-client-sdk packs with no diagnostics. No fix needed.                                                     | Test added to the class-validator fixture |
| Operation names unique across the API    | Not reproducible in Dryv. IR operation names are group-qualified, so the same local name in two groups does not overwrite (`a.List` and `b.List`), registering a name twice in a group is already an error in both authors, and a duplicate in `provides` is collapsed by the contract. | Needs a decision, see below               |

### Decision: operation names across the whole API

The overwrite the gap describes can only happen before Dryv sees the names, when a project merges per-module maps with an object spread, where a later key replaces an earlier one. Options:

1. **Helper that merges registrations and throws on a repeated key** (for example `mergeRegistrations(...maps)`), so a project builds its operation map without a spread. Smallest change, no contract change.
2. **Require local operation names to be unique across the groups of an application** as a validation error (`ir.application.operation_name_duplicate`). This also protects packs that flatten names (one file per local name) but rejects `a.List` and `b.List` in one application, which is valid today.
3. **Make a duplicate entry in `provides` an authoring error** rather than silently collapsing it.

Needs a decision: which of these, if any. Nothing was built.
