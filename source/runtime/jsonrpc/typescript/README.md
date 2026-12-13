# @dryvcode/jsonrpc-runtime

The small shared runtime for Dryv-generated TypeScript JSON-RPC clients. Packs such as `unit/clients/ts-jsonrpc-client` generate typed methods on top of it. It ships TypeScript source (like the generated packages) and uses only `node:` modules, so it runs on Node 20+ and Bun.

```ts
import { RpcClient } from "@dryvcode/jsonrpc-runtime";

const client = RpcClient.stdio({ command: "dryvd", args: ["--stdio"], token }); // or: await RpcClient.socket("/run/user/1000/dryvd.sock")
await client.initialize();
const result = await client.call(
  "files.get",
  { id },
  { signal, timeoutMs: 5000 },
);
client.subscribe("files.FileChanged", (payload) => {});
```

## Protocol

This runtime implements the Dryv protocol, specified in dryv `docs/documentation/reference/protocols/rpc.md` (version `"1"`). Summary of what the client does:

- **Framing.** One JSON object per line, UTF-8, `\n` terminated. Default line limit 16 MiB. No batching.
- **Transports.** `StdioTransport` runs the daemon as a child process (closing stdin asks it to exit; it is killed after 2 s). `SocketTransport` connects to a Unix socket or a Windows named pipe (`\\.\pipe\name`). A `Transport` is `send(line)`, `onLine`, `onClose`, `close`.
- **Handshake.** `initialize` with `{ protocol_version, client, token? }`, then the notification `initialized`. A daemon answering another `protocol_version` closes the session (`RpcErrorCode.ProtocolMismatch`).
- **Errors.** `RpcError` has `code`, `message`, `data`, `failure`, `payload` and `is(failureCode)`. Codes: `1000` declared Failure (`data.failure`, `data.payload`), `1001` cancelled, `1002` not available, `1003` unauthorized, `1004` not initialized, plus the JSON-RPC standard codes. Local-only codes: `-32001` connection closed, `-32002` timeout, `-32003` protocol mismatch.
- **Events.** The notification `event` with `params: { event, payload }`. `subscribe(event, handler)` dispatches on `params.event`; `subscribeAll` sees every Event.
- **Progress.** The notification `progress` `{ id, message?, done?, total? }` reaches the `onProgress` option of the call with that id.
- **Cancellation.** Aborting a call's `signal` (or its `timeoutMs`) rejects it locally and sends the notification `cancel` `{ id }`. A late reply is ignored.
- **Server to client requests.** Not supported: the client answers `-32601`.

## Testing helpers

`@dryvcode/jsonrpc-runtime/testing` has `MockServer` (the protocol engine over handlers, including the handshake, `1003`/`1004`/`1002` answers, events, progress and cancellation), `serveStdio`, `serveSocket`, the handlers of the shared fixture contract and `runTranscript`, which runs the language-neutral conformance transcripts in `source/runtime/jsonrpc/transcripts`.

## Develop

```bash
bun install
bunx tsc -p tsconfig.json
bun test tests
```
