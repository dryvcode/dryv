---
{
  id: DOC-REFERENCE-CONTEXT-SHARED-SEMANTIC-PATH,
  name: "SemanticPathContext",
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

# SemanticPathContext

`SemanticPathContext` is a renderer-friendly semantic path.

## Fields

| Path       | Type       | Meaning                                       |
| ---------- | ---------- | --------------------------------------------- |
| `segments` | `string[]` | Canonical path segments.                      |
| `dotted`   | `string`   | Derived readable path for templates and docs. |

Templates should treat the path as display or generated-code input. They should not parse Runtime IR JSON pointers.
