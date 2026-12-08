---
{
  id: DOC-GUIDE-CONCEPTS-TEMPLATING,
  name: "Templating",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/generation/packs,
          source/plugins/templating,
        ],
    },
}
---

# Templating

Templating defines how Runtime IR becomes files. It _consumes_ meaning and never redefines it.

```text
Runtime IR ─▶ selection ─▶ partitions ─▶ invocations ─▶ planned files
                                             │
                    template analysis ─▶ requirements ─▶ projected context ─▶ render
```

## Pack

A pack is a `dryv.pack.yaml` plus a template tree. It declares:

- **selections**: which IR subjects drive generation and how they're grouped;
- **templates**: selection-driven, global, or export/barrel;
- **output**: dynamic `name`, `path` segments and declared `symbol(s)`;
- **imports / exports**: generated relationships between templates;
- **requires**: renderer providers, which set file extensions such as `.j2` and `.hbs`;
- **inputs**: typed project-supplied configuration.

Static structure lives in the template filesystem. Dynamic placement lives in `output`. The full contract is in [spec/packs](../../reference/general/packs.md).

## Division of responsibility

| Question                                   | Answered by                                |
| ------------------------------------------ | ------------------------------------------ |
| Does this artifact exist?                  | Selection filter + scope, in the pack      |
| Where does it go, and what does it export? | Planning (`output`, filesystem)            |
| What does it import?                       | Planning (`imports` + semantic references) |
| Which context values are materialised?     | Template analysis                          |
| What does the text look like?              | The template                               |

A template condition can change rendered _content_. It never decides whether a planned file exists.

## Renderers are semantically dumb

A Template Server parses its own syntax and reports which context paths a template reads. It then renders an immutable snapshot with strictly the supplied context. It never sees Runtime IR, never selects, and never chooses paths.

## Generated relationships

Packs can generate several representations of one concept (type, entity, validator, DTO) and connect them (`class UserEntity implements User`). The Engine resolves which artifact provides which symbol and the relative path to it. The template renders the target syntax: `import`, `use`, `export`, barrels and so on.

## Explainability

For every invocation, Dryv can say which pack, selection and subjects caused it, why they matched, what context was supplied, which template and renderer ran, and where the output went. This explanation is part of the contract.
