---
{
  id: DOC-REFERENCE-IR-RPC-OPEN-QUESTIONS,
  name: "RPC facet: choices made while the owner was away",
  type: documentation,
  extra:
    {
      status: draft,
      updated: 2026-12-04,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/semantic/interfaces,
        ],
    },
}
---

# RPC facet: choices made while the owner was away

The `rpc` facet was built while the owner was unavailable. Each question below was answered with the most conservative option (the one easiest to loosen later). The owner may overturn any of them; none is a new contract version, since `v1alpha1` is evolved in place.

| #   | Question                                    | Choice made                                                                                                                                                                                   | If the owner disagrees                                                                                             |
| --- | ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| 1   | Facet shape                                 | `facets.rpc` has `description` and an optional `method`. Params, result, errors and notifications come from the Operation (`input`, `output`, `failures`, `emits`).                           | Add typed fields later; existing documents stay valid.                                                             |
| 2   | Default method                              | `<group>.<operation>`: the direct group name, a dot and the registry name, both as written (no case conversion).                                                                              | Change `rpc_method` in `dryv/modules/semantic/operations.py`; validation and context both use it.                  |
| 3   | Registry names that already carry the group | Not special-cased: `files.GetFile` in group `files` gives `files.files.GetFile`. Authors name the method.                                                                                     | Strip a leading `<group>.` in `rpc_method`.                                                                        |
| 4   | Method characters                           | Dot-separated names of `[A-Za-z][A-Za-z0-9_-]*`, and no `rpc.` prefix (reserved by the JSON-RPC specification). Pattern on the contract; prefix rule in validation (`ir.rpc.method_invalid`). | Loosen `RPC_METHOD_PATTERN`.                                                                                       |
| 5   | Collisions                                  | Methods are unique project-wide, defaults and explicit names compared together (`ir.rpc.method_duplicate`).                                                                                   | None expected.                                                                                                     |
| 6   | Ownership                                   | Like `http`, an `rpc` Operation must belong to a feature (`ir.rpc.feature_required`). Group-owned Operations are rejected.                                                                    | Remove the check in `validation/interaction/facets.py` to allow group-owned Operations (loosening breaks nothing). |
| 7   | Requests versus notifications               | Every `rpc` Operation is a request. Emitted Events (`emits`) are the server notifications; the facet has no per-Operation notification switch.                                                | Add a field on the facet later.                                                                                    |
| 8   | `Operation.emissions` (the Event payload)   | Resolved: `operation.emissions[]` projects each emitted Event and its payload. It follows `emits`; the run-time payload value binding is still not projected.                                 | None pending.                                                                                                      |
| 9   | Where the protocol specification lives      | Not written. The facet carries no framing, error shape, notification keys or cancellation; those belong to the spec and the runtime.                                                          | Owner picks the packs repository or `docs/reference`.                                                              |
| 10  | Context exposure                            | `operation.facets.rpc.method` only; `params`, `result`, `failures`, `emits` are the existing `operation.input`, `operation.output`, `operation.failures`, `operation.emits`.                  | Add convenience fields to the facet context if packs want one place to read from.                                  |
| 11  | Engine API protocol and starter CLI         | Unchanged: neither declares Operation facet types (checked), so no edit was needed.                                                                                                           | None.                                                                                                              |
