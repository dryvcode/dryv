# Engine contract

The contract between the Dryv Engine and the program that runs it, over [JSON-RPC on stdio](../../../docs/documentation/reference/protocols/rpc.md): `engine.validate`, `engine.plan`, `engine.generate`, and the `engine.ArtifactGenerated` event. `dryv.ir.yaml` is the only definition; `dryv.yaml` generates the Rust types and client and the Python types and server.

[`server.py`](server.py) serves it. It converts between the generated types and the Engine's own models, and `tests/test_server.py` fails when the two drift apart. The HTTP API keeps its current models.

**Not yet.** `prepare` is not in the contract, so authored (Python, TypeScript) sources need it first. One message is at most 16 MiB, which a large project's result can pass.

On the wire, a union such as a file is `{"kind": "text", "value": {...}}`, and field names are snake case.

## Generate and check

Packs must sit inside the project, so the check copies this folder and `packs/` to a temporary project, generates it, and calls `validate`, `plan` and `generate` from the Rust client:

```bash
bun source/sdk/checks/rpc-packs.ts
```
