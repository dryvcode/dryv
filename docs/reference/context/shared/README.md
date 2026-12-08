---
{
  id: DOC-REFERENCE-CONTEXT-SHARED-README,
  name: "Shared Context Contracts",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-10-05,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/generation/context,
        ],
    },
}
---

# Shared Context Contracts

These files define reusable nested context contracts that are not independent selection subjects.

A subject file must reference these contracts rather than copy their tables.

| Context                | File                                   | Used by                                                                                                                                                 |
| ---------------------- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `NameContext`          | [name.md](name.md)                     | Every named semantic subject, field, port, enum value, generated metadata label and scoped owner.                                                       |
| `SemanticLinkContext`  | [semantic-link.md](semantic-link.md)   | Bounded references to another semantic subject without recursively embedding it.                                                                        |
| `SemanticValueContext` | [semantic-value.md](semantic-value.md) | Schema/composite fields, operation/workflow ports, event payloads, and other semantic value carriers. Failure payloads intentionally use `TypeContext`. |
| `ExplanationContext`   | [explanation.md](explanation.md)       | Advisory notes exposed on semantic subjects and structural metadata.                                                                                    |
| `LifecycleContext`     | [lifecycle.md](lifecycle.md)           | Deprecation, removal and replacement metadata.                                                                                                          |
| `SemanticPathContext`  | [semantic-path.md](semantic-path.md)   | Renderer-friendly semantic paths.                                                                                                                       |

Subject files should link to these contracts instead of repeating their fields. The searchable path-level index is [../catalog.md](../catalog.md).
