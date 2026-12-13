# Conformance transcripts

Language-neutral JSON transcripts of the Dryv JSON-RPC protocol (dryv: `docs/documentation/reference/protocols/rpc.md`) for the shared fixture contract (`users.get`, `users.touch`, `system.ping`, the Event `UserCreated`, token `fixture-token`, daemon version `0.1.0`).

Each file is one fresh session: `steps` is a list of `{ "send": <message or raw line> }` (client to daemon) and `{ "recv": <message> }` (daemon to client, compared as JSON; the string `"*"` in a `message` matches any text). Daemon behaviour the transcripts assume: `users.get` with id `u1` returns the fixed profile, any other id is the declared failure `user_not_found` with the id as payload, and a missing id is `-32602`; `users.touch` emits `UserCreated` (the profile with the given id) before its `null` result; `system.ping` returns `null`.

They are run against the TypeScript mock daemon (`source/runtime/jsonrpc/typescript`), the Rust and Python runtimes and the generated Rust server (`unit/backend/rust-jsonrpc-server`), and are the reference for the generated clients' wire output.
