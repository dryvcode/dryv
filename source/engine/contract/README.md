# Engine contract

The contract between the Dryv Engine and the program that runs it, over [JSON-RPC on stdio](../../../docs/documentation/reference/protocols/rpc.md): `engine.validate`, `engine.plan`, `engine.generate`, and the `engine.ArtifactGenerated` event. `dryv.ir.yaml` is the only definition; `dryv.yaml` generates the Rust types and client and the Python types and server.

**Status.** The Engine still has its own request and result models, and the server over this contract answers only `validate`. `prepare` is not in the contract yet.

On the wire, a union such as a file is `{"kind": "text", "value": {...}}`, and field names are snake case.

## Generate and check

Packs must sit inside the project, so the check copies this folder and `packs/` to a temporary project, generates it, and calls `validate` from the Rust client:

```bash
bun source/sdk/checks/rpc-packs.ts
```
