# Changelog

## 0.2.0

- Optional `operation.usecase` slot. When bound, each router file also holds `<Service>Impl`, which delegates every operation to its use case, a typed `Caller` read from `request.state.caller`, and routes that pass it; a `UseCaseError` becomes an `HTTPException` with its status and `{code, message}` detail.
- Operations that return a list now declare `list[...]` as their response model and service result.

## 0.1.0

- First release in `dryvcode/packs`, copied from the Dryv repository's example `fastapi-backend` pack.
