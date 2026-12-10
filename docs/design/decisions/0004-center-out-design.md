# 0004: Design generation center-out

**Context.** Redesigning Runtime IR and Authoring in the abstract kept producing concepts that packs couldn't use deterministically.

**Decision.** Prove generation from the middle outward first: pack format → selection → artifact graph → template analysis → context requests → demand-driven resolution → real packs and code → tracing. Only then refine Runtime IR and Authoring to fit what was proven. Tasks 01–08 were done this way. Their contracts are now in [reference](../../documentation/reference/README.md).

**Consequences.** Some locked target concepts are ahead of the IR. Operation facets were the main example until [decision 0012](0012-facets-tags-roles-port-names.md). Such gaps are tracked in the roadmap, not papered over with invented equivalences.
