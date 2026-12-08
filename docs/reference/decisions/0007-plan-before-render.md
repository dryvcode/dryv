---
{
  id: DOC-REFERENCE-DECISIONS-0007-PLAN-BEFORE-RENDER,
  name: "0007: Plan everything before rendering",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code:
        [
          source/engine/python/engine/src/dryv/engine/modules/generation/planning,
        ],
    },
}
---

# 0007: Plan everything before rendering

**Context.** Discovering symbols or imports by parsing rendered code ties Dryv to target languages and makes output order-dependent.

**Decision.** Every file path, symbol, generated dependency and export is planned from the pack and IR before any template runs. Declared `output.symbol(s)` are the only authority for symbols. Rendered code is never parsed. Collisions (exact or case-folded) are errors. There's no last-writer-wins.

**Consequences.** A symbol-bearing invocation must own exactly one file. Import cycles between generated files are allowed; ambiguity isn't. See [artifact graph](../general/artifact-graph.md).
