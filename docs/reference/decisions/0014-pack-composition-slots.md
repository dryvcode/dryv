---
{
  id: DOC-REFERENCE-DECISIONS-0014-PACK-COMPOSITION-SLOTS,
  name: "0014: Pack composition through capability slots",
  type: documentation,
  extra: { status: locked, updated: 2026-10-07 },
}
---

# 0014: Pack composition through capability slots

**Context.** A pack can import only from its own templates. Framework packs such as NestJS therefore re-implement DTOs and entities badly instead of using dedicated validation and persistence packs.

**Decision.**

- Dryv defines a closed **slot catalogue** (`schema.validation`, `schema.persistence`, `schema.types`, `property.enum.types`, `operation.client`, `operation.server`). Each slot fixes its subject and the provider's obligation: one symbol per covered subject.
- A pack declares `provides: { <slot>: template }` and `needs: { <slot>: required|recommended|optional }`. Its templates import `#/needs/<slot>`.
- The project lists every pack and binds each consumer's needs: `packs.<name>.bind: { <slot>: {$ref: '#/packs/<provider>'} }`. Nothing is activated implicitly. Different consumers may bind different providers.
- The planner builds one artifact graph across packs. Cross-pack edges appear in `file.dependencies` with `pack` and `slot`, and in the trace.

**Consequences.** Framework packs shrink to framework concerns. Validation and persistence become swappable per project. The pack and usage contracts change in place under `v1alpha1` ([decision 0003](0003-evolve-v1alpha1-in-place.md)).
