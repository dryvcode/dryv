# TypeScript JSON-RPC client pack

Generates a typed TypeScript client for a daemon that speaks JSON-RPC (newline-delimited JSON over a stdio child process or a local socket). It selects Operations with `facet: rpc` and depends on the shared runtime package `@dryvcode/jsonrpc-runtime` (`source/runtime/jsonrpc/typescript` in this repository), which owns framing, correlation, notifications, cancellation, the `rpc.initialize` handshake and the transports. The generated code contains no protocol logic.

| IR                          | Generated                                                                                                    |
| --------------------------- | ------------------------------------------------------------------------------------------------------------ |
| schema, enum, record, composite | `src/models/*`, `src/enums/*`: interfaces and enums (same as `ts-api-client`)                            |
| `rpc` Operation             | `src/operations/<group>/<operation>.ts`: `Params`/`Result` types, a method token and `operation(client, params, options?)` |
| Failure                     | `src/failures/<failure>.ts`: the wire code, `is<Failure>(error)` and a typed `<failure>Payload(error)`       |
| emitted Events              | `src/events.ts`: a payload type and a token per Event in `operation.emissions` (only emitted Events)          |
| all `rpc` Operations        | `src/client.ts`: the `client_class` with one method per Operation and one `on<Event>` per emitted Event      |
| -                           | `src/index.ts`, `package.json`, `tsconfig.json`                                                              |

```ts
import { DaemonClient, isUserNotFound } from "@acme/daemon-client";

const client = await DaemonClient.stdio({ command: "dryvd", args: ["--stdio"], token });
const off = client.onUserCreated((payload) => console.log(payload.displayName));
try {
  const user = await client.getUserProfile({ id: "u1" }, { signal, timeoutMs: 5000 });
} catch (error) {
  if (isUserNotFound(error)) { /* a declared Failure */ }
}
await client.close();
```

`DaemonClient.socket(path)` connects to a Unix socket or a Windows named pipe instead. `client.rpc` is the underlying runtime `RpcClient` for anything not generated.

## From the contract

- Method name: `operation.facets.rpc.method` (the Engine fills in the default `<group>.<operation>`).
- Params: the Operation `input`, always a named object; keys are the field names as written. An Operation without input sends no params.
- Result: the Operation `output` (`void` when none; arrays keep their element type).
- Errors: declared Failures arrive as `RpcError` with code `1000`, `error.failure` (the Failure `code`) and `error.payload`. `is<Failure>(error)` guards and `<failure>Payload(error)` accessors narrow them. The payload is typed from the Failure: a primitive or a referenced Enum, Record, Composite or Schema; a reference to a plain primitive property is `unknown` (the context does not resolve it).
- Events: one typed subscription for every Event an `rpc` Operation emits (`operation.emissions`), dispatching on `params.event`, which is the Event's registry name. Events no `rpc` Operation emits get nothing.
- Wire protocol: dryv `docs/documentation/reference/protocols/rpc.md`, implemented by the runtime.

## Inputs

| Input             | Default            | Meaning                                                           |
| ----------------- | ------------------ | ----------------------------------------------------------------- |
| `package_name`    | `daemon-rpc-client`| Generated package name                                            |
| `package_private` | `false`            | Set `private` in the manifest                                     |
| `client_class`    | `RpcApiClient`     | Name of the generated client class                                |
| `runtime_dependency` | `^0.1.0`        | Version range written for `@dryvcode/jsonrpc-runtime`             |

The pack does not run an install action: the runtime package is not published yet, so install it (or link it) in the generated package yourself.

**Provides:** `operation.client`, `schema.types`, `property.enum.types`.

**Test:** `bun scripts/test-pack.ts unit/clients/ts-jsonrpc-client` generates the fixture (the shared fixture has three `rpc` Operations and an emitted Event), typechecks it with strict `tsc`, runs transcript tests (exact request lines on the wire) and end-to-end tests against a mock daemon over a local socket and over a stdio child process, and finally runs `generate --check` to prove regeneration changes nothing. The runtime has its own tests: `cd source/runtime/jsonrpc/typescript && bun install && bun test`.
