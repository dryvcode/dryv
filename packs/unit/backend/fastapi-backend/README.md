# FastAPI backend pack

Generates a Python package at its destination root:

- `models/`: a Pydantic model per schema, enum and generic, with field constraints, defaults and validated formats;
- `routers/`: for every feature with HTTP operations, an abstract `<Group><Feature>Service` and a `build_<group>_<feature>_router(service)` factory whose routes delegate to the service;
- `__init__.py`: re-exports `models` and `routers`.

The project owns the app, persistence and tests. It implements each service and mounts the router:

```python
app = FastAPI()
app.include_router(build_core_user_management_router(MyUserService()))
```

Services raise `fastapi.HTTPException` for failures such as "not found".

## Use cases

Bind `operation.usecase` (for example to `unit/persistence/sqlalchemy-models`) and every router file also holds `<Group><Feature>ServiceImpl`, constructed with the use cases and delegating to them. Routes pass a typed `Caller`, read from `request.state.caller`, which whatever authenticates the request must set; a use case that needs a policy value refuses a request without one (403). The use cases must come from a pack whose package is `dryv_entities` and which raises `UseCaseError` from `dryv_entities.usecases.support`.

## Use it

Activate `unit/backend/fastapi-backend` under `packs` in your `dryv.yaml`, from a pack source that points at a Dryv checkout; [Using a pack](../../../README.md) shows the source, destination and activation entries.

Generated route arguments are keyword-only, so a required body/header parameter can
follow a query parameter with a FastAPI default without producing invalid Python.
