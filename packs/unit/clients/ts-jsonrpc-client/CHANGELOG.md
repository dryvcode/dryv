# Changelog

## Unreleased

- Type tagged RPC payloads and qualify conflicting group exports. Keep operation names distinct from the event subscription module.

## 0.2.0

- Follow the dryv RPC protocol: `initialize`/`initialized`, `cancel`, `event` notifications dispatched by `params.event`, `progress`, error codes 1000 to 1004.
- Generate Event subscriptions only for emitted Events, typed from `operation.emissions`; type Failure payloads.

## 0.1.0

- First release: models, enums, one typed method per `rpc` Operation, typed failures, event notification tokens and a `client_class` with stdio and local-socket constructors, on `@dryvcode/jsonrpc-runtime`.
