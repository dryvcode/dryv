# dryv-author

A dependency-free Python 3.11+ SDK for declaring software meaning. Use typed schema
classes, registered handles, explicit facets and small domain imports. The compiler captures
those declarations and lowers them to canonical Runtime IR; the SDK does not execute
handlers, evaluate authorization, generate source or choose packs and output paths.

Read the [maintained documentation](../../../../../docs/documentation/reference/authoring/python.md) for configuration, usage, limits and verification.

## Test organization

Tests group properties, schemas, behavior, ownership and public API evidence under `tests/`. Reusable file inputs stay in fixtures; helpers preserve typed scenario inputs and explicit resource cleanup.

A named operation can use `.tags("login")` to participate in the same tag selections as a class declaration.
