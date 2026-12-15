# Backend pack: FastAPI and SQLite

Turns contracts into a FastAPI layer (Pydantic models, abstract services, routers) and a SQLite schema. Jinja renders Python under `templates/api`; Liquid renders SQL under `templates/db` and the route table.

## Activate it

A local pack source must be **inside the project** (the Engine rejects `..`). The runnable examples name `.packs`: `bun run example` copies `examples/packs/{backend,web}` there before each generation and lets the CLI see the git-ignored copy. In your own project, copy the pack folder into the project (and commit it).

Partial activation configuration for an existing project:

```yaml
sources:
  packs:
    # Inside the project: `bun run example` copies examples/packs here.
    examples: { path: .packs }
destinations:
  api: { path: _generated }
packs:
  backend:
    source: { $ref: "#/sources/packs/examples", path: backend }
    destination: { $ref: "#/destinations/api" }
```

The project root must be on Python's import path: generated code imports `_generated.api...`. The project needs a `pyproject.toml`, because the install action adds the dependencies to it.

## What is generated

| Path                         | Content                                                                    |
| ---------------------------- | -------------------------------------------------------------------------- |
| `_generated/api/models/`     | One module per schema and per reusable property (aliases, enums, generics) |
| `_generated/api/routers/`    | One abstract service and one router factory per feature                    |
| `_generated/api/failures.py` | One exception per declared failure                                         |
| `_generated/api/runtime.py`  | Base model, validators, failure and access types                           |
| `_generated/api/routes.md`   | Table of the HTTP routes                                                   |
| `_generated/db/schema.sql`   | SQLite tables, keys, checks and indexes                                    |

## Actions

The pack declares generation actions. They run without any configuration in `dryv.yaml`; `generate --no-actions` skips them. You need `uv` on `PATH`.

| Action             | Stage   | Command                                                                  |
| ------------------ | ------- | ------------------------------------------------------------------------ |
| `python-autofix`   | `files` | `uvx ruff@0.16.6 check --isolated --select=F,I --fix` on generated `.py` |
| `python-format`    | `files` | `uvx ruff@0.16.6 format --isolated` on generated `.py`                   |
| `python-install`   | `final` | `uv add` fastapi and pydantic; `uv add --dev` ruff and pyright           |
| `python-typecheck` | `final` | `uv run pyright .` in the destination folder                             |

Ruff runs isolated, so your Ruff settings do not change generated files. Dependencies are added by name only, so a version range already in your `pyproject.toml`, upper bound included, is kept. The generated code needs fastapi 0.116 and pydantic 2.11 or newer; the action does not raise an older range.

### Sharing a folder with a pack for another language

Dryv merges dependency lists per destination, so a Python and a TypeScript pack activated on **one destination** would each be asked to install both sets, and fail. Give each pack its own destination key; both may point at the same folder:

```yaml
destinations:
  api: { path: _generated }
  web: { path: _generated }
```

## Using the generated API

Partial integration example: implement `MyBooksService` using the generated abstract service before wiring the router.

```python
from fastapi import FastAPI, HTTPException

from _generated.api.routers import build_library_books_router
from _generated.api.runtime import AccessRequest


async def authorize(access: AccessRequest) -> None:
    if access.request.headers.get("X-User") is None:
        raise HTTPException(status_code=401, detail="sign in first")


app = FastAPI()
app.include_router(build_library_books_router(MyBooksService(), authorize))
```

Models are imported from `_generated.api.models`, services and router factories from `_generated.api.routers`.

### Router factories

- `build_<group>_<feature>_router(service)`
- `build_<group>_<feature>_router(service, authorize)` when any operation of the feature requires authentication or a policy. `authorize` has no default.

The hook's type, in `_generated.api.runtime`:

```python
@dataclass(frozen=True)
class AccessRequest:
    operation: str  # qualified name, such as "library.CreateBook"
    authenticated: bool  # the operation requires a signed-in caller
    policies: tuple[tuple[str, ...], ...]  # every group requires at least one match
    request: fastapi.Request


Authorize = Callable[[AccessRequest], Awaitable[None]]
```

The router calls your hook before each protected operation. For `(("library.Member",), ("library.Admin", "library.Librarian"))`, require membership and either of the two roles. Treat an unknown policy as a failed match. Return to allow access or raise `HTTPException` with 401 or 403 to refuse. Your hook evaluates the policy rules.

### Services

Each feature has an abstract `<Group><Feature>Service`. Methods are `async` and keyword-only:

- a schema input arrives as `input`: `async def create_book(self, *, input: BookCreate) -> Book`
- an `Input` class arrives as one argument per field: `async def rename_book(self, *, id: Id, title: Title) -> Book`
- no output means `-> None` and status 204; a list output means `-> list[Book]`

### Declared failures

Raise the class from `_generated.api.failures`:

```python
raise BookNotFound()
raise BookNotFound("no book with that id")
raise DuplicateCode(
    input, "that code is taken"
)  # a failure with a payload takes it first
```

The router answers with the status the operation declares and the body `{"detail": {"code": "BOOK_NOT_FOUND", "message": "...", "payload": null}}`. An undeclared failure is an ordinary exception (status 500).

## Models

- **JSON keys are the authored field names** (`writerId`); Python attributes are `snake_case` (`writer_id`). Pydantic also accepts the attribute name as input.
- Unknown fields are rejected.
- "Optional" and "nullable" are independent. An optional field that is not nullable may be omitted but not sent as `null`, and is left out of responses while unset. Do not pass `None` for it in Python either: omit it.
- All of a string's patterns and its format are enforced together, with the same rules as the Dryv validator. `html`, `markdown`, `yaml`, `csv`, `phone`, `path` and `file-path` accept any text.
- Pydantic converts compatible values (`"5"` is accepted for an integer).
- A property typed `unknown` becomes `object`; `dynamic` becomes `Any`.

## Database

`schema.sql` is for SQLite. Apply it with `connection.executescript(...)`.

- A table is created for every schema with a storage facet. Its name is the storage name, else the schema name in `snake_case`. Storage namespaces and stores are ignored: table names must be unique.
- Columns are the field names in `snake_case` (`writer_id`).
- Booleans are `INTEGER` 0/1; dates and times are ISO text; arrays, records, tuples, generics and nested schemas are JSON text.
- Primary keys, foreign keys with their delete and update rules, unique and plain indexes, `NOT NULL`, defaults, and `CHECK`s for booleans, enums and invariants are generated. Length, range and pattern rules are enforced by the API only.
- Tables are ordered so that referenced tables come first.
- SQLite enforces foreign keys only on connections that run `PRAGMA foreign_keys = ON`. The script sets it for its own connection; your application must set it on every connection.
- **There are no migrations.** The script only creates what is missing. After changing a table, delete (reset) the database.

## Unsupported

Generation stops with a message naming the field or operation for:

- union and geometry types; `interval`, `year-month` and `month-day` types; temporal constraints
- computed defaults; defaults on structured types; invariants too complex to express as comparisons
- `form` and `multipart` bindings; representations other than JSON; response headers
- unbound input fields; binding single fields of a schema input (bind the whole input, or declare an `Input` class); an HTTP operation outside a feature; a declared failure without an HTTP status
- storage constraints other than references; partial or non-btree indexes; foreign keys on arrays, to schemas without storage, or in a cycle

Also unsupported, with a less specific error from the renderer: unions or objects nested inside records, tuples or generics, and types nested more than two levels.

Not generated at all: events, workflows, schedules, WebSocket and RPC facets, field-level read and write policies, and execution settings (rate limits, caching, retries, transactions). They are declaration-only here.

Two declarations with the same local name in different groups produce the same module name, which planning rejects.

## Test

```bash
bun source/sdk/checks/packs.ts backend
```

It renders `tests/fixture/contracts/author.py` (committed as `dryv.ir.yaml`), serves the routes over HTTP, applies the schema to SQLite, checks the shared validation cases in [`../cases.json`](../../../../examples/packs/cases.json), and checks that generation is deterministic and refuses unsupported contracts. After editing the contract, recompile the IR:

```bash
cd examples/packs/backend/tests/fixture
../../../../../source/plugins/authoring/python/compiler/.venv/bin/python -c '
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
import sys
ir = compile_ir(capture_author_entrypoint("contracts/author.py", python_executable=sys.executable).state)
open("dryv.ir.yaml", "w").write(ir.model_dump_json(by_alias=True, exclude_none=True, indent=2) + "\n")
'
```
