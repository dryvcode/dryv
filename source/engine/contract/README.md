# Engine contract

The contract between the Dryv Engine and the program that runs it, over [JSON-RPC on stdio](../../../docs/documentation/reference/protocols/rpc.md): `engine.prepare`, `engine.validate`, `engine.plan`, `engine.generate`, and the `engine.ArtifactGenerated` event. `dryv.ir.yaml` is the only definition; `dryv.yaml` generates the Rust types and client and the Python types and server.

[`dryv_engine_stdio.py`](dryv_engine_stdio.py) serves it. It converts between the generated types and the Engine's own models, and `tests/test_server.py` fails when the two drift apart. The HTTP API keeps its current models.

**Not yet.** `prepare` says what an authored (Python, TypeScript) source needs, but the Engine cannot yet take the compiled result over this connection, so only IR sources can be planned and generated. One message is at most 16 MiB, which a large project's result can pass.

On the wire, a union such as a file is `{"kind": "text", "value": {...}}`, and field names are snake case.

## Run it

Source setup generates the Python packages with [`build.py`](build.py), which uses the Engine in process, and installs the `dryv-engine-stdio` command in the tool venv:

```bash
.dryv/venv/bin/dryv-engine-stdio
```

A client starts that command and talks JSON-RPC on its stdin and stdout.

## Generate and check

Packs must sit inside the project, so the check copies this folder and `packs/` to a temporary project, generates it, and calls `prepare`, `validate`, `plan` and `generate` from the Rust client:

```bash
bun source/sdk/checks/rpc-packs.ts
```
