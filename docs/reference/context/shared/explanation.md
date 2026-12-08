---
{
  id: DOC-REFERENCE-CONTEXT-SHARED-EXPLANATION,
  name: "ExplanationContext",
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

# ExplanationContext

`ExplanationContext` carries advisory notes attached to semantic subjects or structural metadata.

## Fields

| Path   | Type                                                            | Meaning            |
| ------ | --------------------------------------------------------------- | ------------------ |
| `kind` | `info\|hint\|security\|usage\|implementation\|warning\|example` | Advisory category. |
| `text` | `string`                                                        | Human explanation. |

Explanations are documentation and generation guidance. They are not hidden policy, validation, ownership or routing rules.
