---
{
  id: DOC-REFERENCE-DECISIONS-0001-RUNTIME-IR-IS-SOLE-AUTHORITY,
  name: "0001: Runtime IR is the only semantic authority",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0001: Runtime IR is the only semantic authority

**Context.** Dryv has several authoring languages, many packs and renderers, and several clients. If any of them defined meaning of its own, the models would diverge.

**Decision.** Canonical Runtime IR (`dryv.ir/v1alpha1`) is the single source of software meaning. Authoring compiles _into_ it. Packs, context and renderers consume projections of it. The API and Clients transport it. Generated code never becomes an authority.

**Consequences.**

- Every other layer is checked against the question "does this define meaning?". If it does, the meaning moves into the IR or is rejected.
- Equivalent authoring in any language must produce equivalent IR.
- A new canonical concept needs stable, language-neutral meaning that existing concepts can't express ([glossary](../../guide/glossary.md)).
