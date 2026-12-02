---
{
  id: DOC-REFERENCE-DECISIONS-0020-APPROVED-OPERATION-QUERY-SCOPE,
  name: "0020: Approved operation query scope",
  type: documentation,
  extra: { status: locked, updated: 2026-11-05 },
}
---

# 0020: Approved operation query scope

**Context.** The repository has query projections and reusable Policies, but no trusted record-scope contract. Proposal 11 compared the existing contracts and listed unresolved semantic choices. On 2026-11-05 the owner approved proposal 11 for implementation, including its Operation ownership, conjunctive filtering, no-inference and fail-closed behavior. Earlier owner answers specified Policy-provided values, attached-policy binding, record-selecting operation coverage, evaluator-to-operation-context handoff, and explicit validation rejection of client-supplied scope fields.

**Decision.** Add optional operation-owned query scope to the existing `dryv.ir/v1alpha1` contract. Each binding identifies a persisted field directly through a `SchemaFieldRef` and a named value in a Policy's `context.provides`. The referenced Policy must be listed in `Operation.access.policies`. The Engine validates the target Schema field, persistent storage, provided key, and type compatibility. On 2026-11-05 the owner clarified that the scope target is a direct persisted-field reference; query and read projections are used to resolve client-visible aliases where present, but are not required to locate the target for detail/update/delete inputs. This supports the approved coverage even when an Operation uses a path ID plus edit body and no query projection. The exact typed wire shape is implemented in Task `TSK-34E310511821` and must preserve these semantics.

Scope applies to Operations with roles `detail`, `list`, `search`, `update`, and `delete`, because each selects existing record(s). Create-only operations are excluded. For update/delete, scope constrains record selection and does not change the submitted payload. An Operation with no explicit scope retains its existing behavior, and no scope is inferred from names, role, Group, relation or transport.

At execution, trusted values are supplied by the Policy evaluator in operation context. A missing required value fails closed. Query execution combines every trusted scope predicate conjunctively with ordinary client filters. A client attempt to submit a scope-bound field, including a query-projection alias resolving to that field, is rejected explicitly during request validation and never reaches query execution as a caller filter. Exact diagnostic codes/messages and HTTP status mapping remain target implementation details; no HTTP status is canonical.

**Boundaries.** The Engine does not evaluate Policies or access a database. Packs consume validated typed scope facts. Application-owned policy evaluation supplies trusted values, and application-owned query execution applies the resulting scope constraints conjunctively. Dryv must not infer tenant or ownership values from request path/query data, emit a permissive fallback, or generate persistence side effects. Authentication guards, actor identity, transactionality, atomic writes, and policy-combination behavior outside the explicitly bound scope value remain outside this decision.

**Consequences and evidence (2026-11-05).** The optional scope meaning is implemented in place on `v1alpha1`; no alias or migration layer is introduced. Both Authors lower equivalent meaning to canonical IR. Generation context and the NestJS pack expose the trusted binding separately from client input and resolve matching aliases through projections. Engine, TypeScript/Python parity, context, and pack tests pass. The maintained authenticated Core journey demonstrates scoped list/detail/update/delete selection, conjunctive in-memory predicates, explicit alias rejection and fail-closed missing values. CAP-OPERATION-SCOPING is Demonstrated for this application integration boundary. Dryv still does not evaluate Policies or generate database predicates. The implementation is recorded in the completed query-scope Task group; release and CI trigger policy are unchanged.
