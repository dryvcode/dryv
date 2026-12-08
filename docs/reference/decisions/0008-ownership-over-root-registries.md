---
{
  id: DOC-REFERENCE-DECISIONS-0008-OWNERSHIP-OVER-ROOT-REGISTRIES,
  name: "0008: Meaning lives with its owner",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code: [source/engine/python/engine/src/dryv/engine/contracts/semantic],
    },
}
---

# 0008: Meaning lives with its owner

**Context.** Early IR drafts had root registries for `sources`, `storage`, `exposures` and `presentations`, which duplicated relationships held elsewhere.

**Decision.** Every semantic fact has one owner. Root registries exist for lookup. Ownership lives in the concept:

| Concept                               | Owner                                                                              |
| ------------------------------------- | ---------------------------------------------------------------------------------- |
| Field sources                         | `Schema.fields.*.sources`                                                          |
| Storage                               | `Schema.facets.storage`                                                            |
| Exposures (HTTP, WebSocket, schedule) | `Operation.exposures`                                                              |
| Presentations                         | `View.presentations`                                                               |
| Feature membership                    | the declaration's `feature` ([0011](0011-declaration-owned-feature-membership.md)) |

Operation and workflow ports are ordered lists referenced by `{$ref, direction, index}`, never keyed maps or physical pointers. Schema fields are flat (`optional`, `nullable`, `array`) with no `usage` wrapper.

**Consequences.** Removed: root `sources`, `storage`, `exposures`, `presentations`, `PresentationRef` and keyed I/O. Earlier documents that show those shapes are wrong.
