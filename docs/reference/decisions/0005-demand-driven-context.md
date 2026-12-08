---
{
  id: DOC-REFERENCE-DECISIONS-0005-DEMAND-DRIVEN-CONTEXT,
  name: "0005: Demand-driven template context",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code:
        [
          source/engine/python/engine/src/dryv/engine/modules/generation/context,
        ],
    },
}
---

# 0005: Demand-driven template context

**Context.** Eagerly expanding every reference and name variant for every template wasted memory, blurred cache keys, and exposed far more than templates used.

**Decision.** The context vocabulary is finite and static. Template Servers analyse templates and report the exact paths they read. The Engine validates those paths and materialises only them. Unrequested keys are absent. Requested but absent values become `null` or `[]`.

**Consequences.** Renderers must render strictly, so any unanalysed access fails. Name variants are computed only when requested. Dynamic access falls back to bounded subtrees that stop at context-reference boundaries. See [context resolution](../general/context-resolution.md).
