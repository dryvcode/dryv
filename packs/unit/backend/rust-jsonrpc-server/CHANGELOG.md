# Changelog

## Unreleased

- Reject approval deadlines that exceed the authored lifetime.

## 0.5.0

- Enforce single-use, expiring approval of the declared inputs before RPC dispatch.

## 0.1.0

- First release: serde models and enums, one service trait per group, a dispatcher, typed Event emission (`EmitEvents`) and declared Failures mapped to error code 1000, on `dryv-jsonrpc-runtime`.
