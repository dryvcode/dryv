---
{
  id: DOC-REFERENCE-DECISIONS-0016-SINGLE-V1-LINE-WITH-TIERS,
  name: "0016: One v1 line, work split into tiers",
  type: documentation,
  extra: { status: superseded, updated: 2026-11-03 },
}
---

# 0016: One v1 line, work split into tiers

**Superseded.** Decision [0003](0003-evolve-v1alpha1-in-place.md) now owns both in-place contract evolution and the Core/Later planning-tier rule. This record is retained to preserve history and must not be treated as a second version-policy authority.

**Context.** Dryv is pre-release and contracts evolve in place ([0003](0003-evolve-v1alpha1-in-place.md)). A second major version is not planned until late 2027, so features added now cannot wait for it. Splitting scope into versions would hide real dependencies.

**Decision.**

- Every capability added now belongs to the v1 line, including ones that break existing contracts.
- Planning separates work into tiers, not versions: **Core** (a backend, a frontend and shared theme tokens connected across one project) and **Later** (heavier vocabulary and ecosystem work that waits for Core).
- Breaking changes are allowed in v1 when they improve the contracts. Do not add compatibility layers, aliases or new version identifiers.
- Docs and tasks do not describe planned work as belonging to a later major version.

**Consequences.** The capability registry records the tier, owner and maturity of each capability. Moving something between tiers is a roadmap edit, not a version decision.
