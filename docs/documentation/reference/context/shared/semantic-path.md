# SemanticPathContext

`SemanticPathContext` is a renderer-friendly semantic path.

## Fields

| Path       | Type       | Meaning                                       |
| ---------- | ---------- | --------------------------------------------- |
| `segments` | `string[]` | Canonical path segments.                      |
| `dotted`   | `string`   | Derived readable path for templates and docs. |

Templates should treat the path as display or generated-code input. They should not parse Runtime IR JSON pointers.
