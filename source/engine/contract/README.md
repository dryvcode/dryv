# Engine contract

The contract between the Dryv Engine and the program that runs it, over [JSON-RPC on stdio](../../../docs/documentation/reference/protocols/rpc.md): `engine.prepare`, `engine.validate`, `engine.plan`, `engine.generate`, `engine.ingest`, `engine.finalize`, `engine.discard`, and the `engine.ArtifactGenerated` event. `dryv.ir.yaml` is the only definition; `dryv.yaml` generates the Rust types and client and the Python types and server.

[`dryv_engine_stdio.py`](dryv_engine_stdio.py) serves it. It converts between the generated types and the Engine's own models, and `tests/test_server.py` fails when the two drift apart. The HTTP API keeps its current models.

## Authored sources

The Engine never runs a compiler. For a Python or TypeScript source:

1. `engine.prepare` names the compiler and entrypoint.
2. The client runs the compiler, giving it a new build id as its `session_id`.
3. `engine.ingest` takes the compiler's output lines, in order and in as many batches as suit the client.
4. `engine.finalize` accepts the build.
5. `validate`, `plan` and `generate` take `build_id` for the main source and `source_builds` (source name to build id) for any others.
6. `engine.discard` releases the build. Until then it serves any number of requests.

A refused line drops the whole build. To cancel a compile, discard its build. An unfinished build cannot be used.

One message is at most 16 MiB, which a large project's result can pass.

On the wire, a union such as a file is `{"kind": "text", "value": {...}}`, and field names are snake case.

## Run it

Source setup generates the Python packages with [`build.py`](build.py), which uses the Engine in process, and installs the `dryv-engine-stdio` command in the tool venv:

```bash
.dryv/venv/bin/dryv-engine-stdio
```

A client starts that command and talks JSON-RPC on its stdin and stdout.

## Generate and check

Packs must sit inside the project, so the check copies this folder and `packs/` to a temporary project, generates it, and drives every operation from the Rust client, compiling a Python and a TypeScript source (it needs Node and Bun):

```bash
bun source/sdk/checks/rpc-packs.ts
```
