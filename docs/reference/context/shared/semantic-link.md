---
{
  id: DOC-REFERENCE-CONTEXT-SHARED-SEMANTIC-LINK,
  name: "SemanticLinkContext",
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

# SemanticLinkContext

`SemanticLinkContext` is a bounded link to another semantic subject.

It lets templates compare or name a related subject without forcing Dryv to materialize that subject's full context.

## Fields

| Path      | Type                     | Meaning                                                                            |
| --------- | ------------------------ | ---------------------------------------------------------------------------------- |
| `id`      | `string`                 | Opaque stable semantic identity. Templates may compare it but must never parse it. |
| `subject` | `SubjectName`            | Exact target subject, such as `schema`, `operation` or `property.enum`.            |
| `name`    | [`NameContext`](name.md) | Resolved target naming.                                                            |

Links are deliberately not recursive. If a template needs the complete target context, that complete context must be requested through the documented subject path that owns it.
