# dryv-compiler

`dryv-compiler` is the Python Author compiler/provider for Dryv.

It captures the typed `AuthorState` snapshot from the project's `dryv.app(...)` (in the project's own Python, via the packaged `resources/bootstrap.py`), resolves author handles to canonical JSON Pointers, and lowers the states into `dryv.ir/v1alpha1`. Engine contract models and `validate_runtime_ir` remain the final semantic authority. The standalone provider emits protocol records without requiring an Engine installation; optional Engine validation is a separate proof.

## Commands

```bash
dryv-py doctor ./author.py
dryv-py compile ./author.py
dryv-py stdio
```

`stdio` uses the canonical Dryv Authoring Protocol.

Request example:

```json
{
  "type": "compile-request",
  "session_id": "build-1",
  "entrypoint": "./author.py",
  "protocol_versions": ["dryv.authoring/v1alpha1"],
  "runtime_ir_versions": ["dryv.ir/v1alpha1"],
  "batch_size": 64
}
```

Provider messages use canonical types such as:

```text
provider-hello
begin
batch
diagnostic
end
error
cancelled
```

## How lowering works

```text
dryv.app(...).snapshot()        typed AuthorState (dryv.author.contracts)
    ↓ modules/resolution/index.py          identities → canonical names and pointers
    ↓ modules/lowering/encode.py         states → canonical JSON; query "*" expansion;
                                projection selections → canonical projection fields
    ↓ modules/lowering/compile.py        canonical record lowering; optional Engine validation
    ↓ modules/protocol/records.py       one record per registry entry, with author origins
```

Author states mirror canonical shapes, so lowering is structural. Registry names are group-qualified (`group.Name`). The app itself is emitted as the application named by its key.

Fixture: `tests/mapping/test_declarations.py` compiles `tests/fixtures/catalog_app.py`, a multi-group catalog application, and checks the resulting Runtime IR shape.

Operation scope bindings use `scope_binding(schema.field("field"), policy_ref, "providedName")` and are lowered to the same canonical `scope.bindings` shape as TypeScript authoring. The compiler resolves declaration references and orders bindings deterministically; it does not evaluate Policies or build database queries.

## Canonical naming

The compiler must normalize Dryv-owned wire vocabulary regardless of Python Author implementation details:

```text
Dryv-owned object keys     -> lower_snake_case
Dryv-owned fixed values    -> lower-kebab-case
Authored identifiers       -> preserve exactly
Reserved/external tokens   -> preserve governing spelling
```

Canonical examples include:

```text
session_id
runtime_ir_version
property-primitive
property-generic
provider-hello
$ref
```

The compiler must never apply a blind recursive case converter because authored names and standards-owned values are opaque.

See `docs/documentation/reference/ir/naming.md` and `docs/documentation/reference/ir/properties.md`.

## Responsibility boundary

The compiler may:

- validate Author/compiler compatibility;
- inspect and execute the Python authoring environment;
- validate Python Author state;
- resolve symbolic relationships;
- classify implementation-specific declarations into canonical concepts;
- normalize canonical key/value spelling;
- compile to Runtime-owned IR contracts;
- stream deterministic Authoring Protocol records;
- preserve source/provenance diagnostics.

It must not:

- create a competing semantic model;
- generate application source code;
- select template packs;
- choose output paths;
- write generated project files;
- own persisted Runtime serialization.

Equivalent Python and TypeScript authored meaning must converge on equivalent canonical Runtime IR.

## Development

```bash
uv sync
uv run ruff format .
uv run ruff check --fix .
uv run mypy
uv run pytest
uv build
```
