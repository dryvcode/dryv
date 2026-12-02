---
{
  id: DOC-REFERENCE-DECISIONS-0003-EVOLVE-V1ALPHA1-IN-PLACE,
  name: "0003: Evolve `v1alpha1` in place",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0003: Evolve `v1alpha1` in place

**Context.** Dryv is pre-release and nothing frozen has shipped. Keeping several alpha versions would create duplicate contracts and migration layers for shapes that were never promised.

**Decision.** All contracts (IR, pack, usage, authoring, templates, context, trace) stay at `v1alpha1`. A better design updates `v1alpha1` and all its implementations, tests and docs together. Don't add `v1alpha2`, `v1beta1`, `v2`, compatibility aliases, fallback parsers or migration adapters.

Product planning inside this contract family uses two delivery tiers. **Core** is the dependency-ordered work required for the current usable product journey. **Later** is valid work that waits for Core dependencies or evidence. These are planning tiers, not contract versions, compatibility promises or parallel product lines. Breaking improvements approved before release remain changes to the existing `v1alpha1` family.

**Consequences.** Loaders reject retired shapes instead of converting them. A version bump is a deliberate product decision that needs explicit approval and its own decision record. Registry and roadmap entries must use Core or Later for scheduling and must not imply a new contract family.
