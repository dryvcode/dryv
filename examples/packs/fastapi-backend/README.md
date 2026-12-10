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

An HTTP `query-object` binding is generated as a Pydantic model parameter with FastAPI's `Query()` marker, so its declared fields arrive from GET query parameters instead of a request body. The fixture exercises create, detail, filtered list and update routes; update uses the authored edit projection and rejects fields outside that shape.

**Test:** `bun source/sdk/checks/packs.ts fastapi-backend` renders the flagship IR into a small app with in-memory services and runs its tests against the real endpoints.

Generated Python imports use workspace-root package paths, such as `app.gen.models.user`, so the workspace root must be on Python’s import path. Parent-relative imports are forbidden.
