# Changelog

## 0.3.0

- The router no longer imports from a fixed use case package. It imports each use case from the address the project configures for the use case pack's destination (`imports` with `prefix`, `separator: "."`, `extension: strip`; generation fails with a message when it is missing), and answers any exception carrying `status`, `code` and `message` as an `HTTPException`.

## 0.2.0

- Optional `operation.usecase` slot. When bound, each router file also holds `<Service>Impl`, which delegates every operation to its use case, a typed `Caller` read from `request.state.caller`, and routes that pass it; a `UseCaseError` becomes an `HTTPException` with its status and `{code, message}` detail.
- Operations that return a list now declare `list[...]` as their response model and service result.

## 0.1.0

- First release in `dryvcode/packs`, copied from the Dryv repository's example `fastapi-backend` pack.
