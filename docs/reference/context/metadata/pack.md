---
{
  id: DOC-REFERENCE-CONTEXT-METADATA-PACK,
  name: "pack \u2014 pack configuration metadata context",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/generation/context,
        ],
    },
}
---

# pack — pack configuration metadata context

**Selectable subject:** no  
**Context root:** `pack`

`pack` exposes only bounded configuration declared by the active pack.

## Context

```text
pack.inputs.<declared-key>
```

Keys come from `dryv.pack.yaml inputs:`. Values come from the consuming project's root `dryv.yaml` pack activation or the pack-declared default.

No undeclared key exists.

Pack inputs are configuration, not Runtime IR semantics, and must never become an untyped options dictionary.

Example:

```hbs
export const packageName = "{{pack.inputs.package_name}}";
```

Template analysis validates literal input keys against the loaded pack declaration. Context resolution resolves only requested keys.
