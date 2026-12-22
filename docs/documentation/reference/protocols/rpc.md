# JSON-RPC protocol for Dryv-generated daemons

This is the wire protocol that packs generating from the [`rpc` facet](../ir/operations.md#rpc) implement, so a generated server and a generated client agree. It is JSON-RPC 2.0 with the fixed conventions below. Packs and their shared runtimes link here; they do not restate it. The Runtime IR decides _what_ is callable (method, params, result, failures, emitted Events); this page decides _how_ it travels.

## Transport and framing

- Messages are UTF-8 JSON objects, one per line, separated by `\n` (newline-delimited JSON). A message contains no raw newline; JSON escapes carry newlines inside strings. A receiver ignores empty lines.
- The same framing is used on every transport: a child process's stdin and stdout (stdout carries protocol messages only; logs go to stderr), and a local socket (a Unix domain socket, or a Windows named pipe).
- One connection is one session. Closing the connection ends the session and cancels its requests.
- There is no batching in v1. A line holding a JSON array is an invalid request.

## Methods, params and results

- The method is `facets.rpc.method` of the Operation, else `<feature>.<operation>`: the owning feature's name and the Operation's own name, never the group (an explicit method wins and an opted-out Operation has none; see [RPC facet](../ir/operations.md#rpc)). Generated clients and servers use this one name. `rpc.` is reserved by JSON-RPC and never used.
- `params` is always a JSON object keyed by the Operation's input field names, or, when the input is a schema, the schema's fields. Positional params are not accepted. An Operation without input takes `{}` or no `params`.
- `result` is the Operation output serialized as JSON, or `null` when the Operation has no output.
- Every `rpc` Operation is a request and gets exactly one response. Request `id` is a string or an integer, unique within the session.

## Errors

Every error uses one shape:

```json
{
  "code": 1000,
  "message": "file not found",
  "data": { "failure": "file_not_found", "payload": { "id": "..." } }
}
```

- JSON-RPC's reserved codes (`-32768` to `-32000`) keep their standard meaning for protocol faults: parse error, invalid request, method not found, invalid params, internal error.
- Dryv codes are positive and fixed by kind, so they never change when a contract gains Failures:

| Code   | Meaning                                                                                   |
| ------ | ----------------------------------------------------------------------------------------- |
| `1000` | A declared Failure of the Operation. `data.failure` is the Failure's `code`.              |
| `1001` | The request was cancelled.                                                                |
| `1002` | Not available (for example the reserved agent port, or a method the daemon does not run). |
| `1003` | Unauthorized: the handshake token is missing or wrong.                                    |
| `1004` | Not initialized: a request arrived before `initialize` completed.                         |
| `1005` | Busy: the session has too many requests in flight. Retry when one finishes.               |

- For code `1000`, `data.failure` is the Failure's `code` string from the IR (stable, snake case by convention) and `data.payload` is its typed payload when the Failure declares one. `message` is for people and is not matched by clients.
- A client treats an unknown positive code as a failed call and surfaces `message` and `data` as they are.

## Events as notifications

An Event an Operation emits (`operation.emissions` in the [template context](../context/operation.md)) is sent from the server to the client as a notification, which has no `id` and expects no response:

```json
{
  "jsonrpc": "2.0",
  "method": "event",
  "params": { "event": "files.FileChanged", "seq": 42, "payload": {} }
}
```

- `params.event` is the Event's registry name and `params.payload` its payload serialized as JSON.
- The method name `event` is the same for every Event; clients dispatch on `params.event`.
- `params.seq` numbers the daemon's Events in emission order, so it increases but may skip numbers a session does not follow.
- A session receives the Events its own requests cause. To follow other Events too, it subscribes.

## Subscribing and resuming

```json
{
  "jsonrpc": "2.0",
  "id": 9,
  "method": "subscribe",
  "params": {
    "events": ["files.FileChanged"],
    "after": 42,
    "epoch": "7-1700000000"
  }
}
```

```json
{
  "jsonrpc": "2.0",
  "id": 9,
  "result": { "epoch": "7-1700000000", "seq": 57, "truncated": false }
}
```

- All params are optional. `events` limits what is followed; without it every Event is.
- An Event may carry `params.scope`, a string the daemon chooses for what it concerns (such as a checkout). `scopes` follows only those, plus Events without a scope. It filters and does not grant or restrict access. Live delivery and replay filter the same way.
- With `after`, the server replays the retained Events after that sequence number, then continues live, without gaps or repeats. The response comes before the replay.
- `epoch` identifies one daemon run. `truncated: true` means Events after `after` are gone (too old, or the daemon restarted), so the client reloads the state they described.
- A later `subscribe` replaces the earlier one. A client that reads too slowly is disconnected and can resume.
- `subscribe` is not an Operation; a daemon that supports it reports the `resume` capability.

## Progress

A long operation may report progress with a notification keyed by the request `id` it belongs to (its operation id):

```json
{
  "jsonrpc": "2.0",
  "method": "progress",
  "params": { "id": 7, "message": "copying", "done": 3, "total": 10 }
}
```

`id` is required. `message`, `done` and `total` are optional; `done` and `total` are non-negative integers. Progress is advisory and never replaces the response.

## Cancellation

A client cancels a request with a notification:

```json
{ "jsonrpc": "2.0", "method": "cancel", "params": { "id": 7 } }
```

The server stops the work when it can and answers the original request with error `1001`. Cancelling an unknown or finished request is ignored. Work that finished anyway is answered with its normal result.

## Handshake

The first request on a session is `initialize`. Before it succeeds, every other request fails with `1004`.

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize",
  "params": {
    "protocol_version": "1",
    "client": { "name": "dryv-cli", "version": "0.1.0" },
    "token": "<local token>"
  }
}
```

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocol_version": "1",
    "daemon_version": "0.1.0",
    "capabilities": {
      "events": true,
      "progress": true,
      "cancel": true,
      "resume": true
    }
  }
}
```

- `protocol_version` is this document's version, `"1"`. A server that does not speak the client's version answers `-32003` and closes the session; a client that does not speak the server's closes it.
- `token` is the local access token the daemon issued to its local clients. A missing or wrong token fails with `1003`, and the server closes the session after answering.
- `capabilities` lists optional protocol features the daemon supports; unknown keys are ignored by clients. Capabilities describe the protocol, not the Operations (methods are known from the contract).
- `initialize` is not an Operation: it is defined here, not in the IR. After a successful response the client sends the notification `initialized` (no params); the server may start sending notifications once it has received it.

## Reserved agent port

The method namespace `agent.` is reserved. A daemon that does not implement it answers every `agent.*` request with error `1002` (not available) and the message `not available`. A contract may declare `agent.*` Operations so clients can be generated ahead of the daemon.

## Versioning

This document describes protocol version `"1"`. Additions that old peers can ignore (new capabilities, new optional fields) keep the version. A change old peers cannot ignore changes `protocol_version`.
