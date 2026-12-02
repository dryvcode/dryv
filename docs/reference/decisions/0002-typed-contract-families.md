---
{
  id: DOC-REFERENCE-DECISIONS-0002-TYPED-CONTRACT-FAMILIES,
  name: "0002: Typed contracts in separate families",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0002: Typed contracts in separate families

**Context.** Early planners walked `dict[str, Any]` trees and parsed `$ref` strings everywhere, which hid structure and let layers leak into each other.

**Decision.**

- Every known structure is a named typed contract (Pydantic `ContractModel`, TS interfaces or discriminated unions). Raw mappings exist only inside parsers and encoders at I/O boundaries.
- There are four separate model families, connected only by typed resolvers:

| Family     | Holds                       | Examples                                                          |
| ---------- | --------------------------- | ----------------------------------------------------------------- |
| Runtime IR | Meaning                     | `Schema`, `Operation`, `SchemaRef`                                |
| Context    | Renderer-facing projections | `SchemaContext`, `FileContext`                                    |
| Planning   | Generation decisions        | `SelectionPartition`, `TemplateInvocation`, `PlannedFileArtifact` |
| Protocol   | Transport                   | `TemplateAnalysisRequest`, `RenderRequest`                        |

- Data flows one way: IR → context. There's no fully expanded "context IR" clone. JSON is produced only at the renderer boundary.
- No free `options`, `metadata` or `extra` bags. Only share types whose meaning is genuinely identical.

**Consequences.** Strict mypy, Ruff and TS typecheck are build requirements. A function that needs many string-key lookups is a sign that a type is missing. See [agents/typed-contracts](../../agents/typed-contracts.md).
