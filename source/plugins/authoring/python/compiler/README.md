# dryv-compiler

The Python authoring provider compiles `dryv.author` declarations to canonical
`dryv.ir/v1alpha1` and streams the existing Dryv Authoring Protocol. It executes authoring
source in the project's Python interpreter and preserves declaration identities and origins.
It does not generate application source, select packs or choose output paths.

## Install and run

```bash
uv add --dev dryv-author dryv-compiler
dryv-py doctor ./author.py
dryv-py compile ./author.py
dryv-py stdio
```

The distribution is `dryv-compiler`; its Python namespace is `dryv.compiler`.
The executable stays `dryv-py`. The published compiler depends on the author SDK and
`packaging`, without requiring the Engine runtime or any Platform login or service.

Expose one module-level authored application or explicit project in `author.py`. An explicit
project may compose several applications. Use the dependency-free author SDK from your
project environment; keep the compiler and author representation compatible.

## Compiler structure

`contracts/` contains typed execution reports, diagnostics, protocol messages and JSON
boundary values. Implementation modules separate project execution, snapshot parsing,
reference resolution, canonical lowering and protocol sessions. `resources/bootstrap.py`
runs in the project interpreter and imports only the author SDK and standard library.

Snapshot transport accepts a closed registry of authored contract classes. Each capture owns
its identity table, and conflicting identity labels fail. It cannot import arbitrary modules
named by snapshot data. Source registration, ownership and canonical validation remain
separate checks.

Engine validation is the semantic authority. Integration tests and optional local helpers
use `dryv.engine` to validate complete compiled IR. The published streaming path leaves that
validation to the consuming Engine; it does not imply that declarations execute application
behavior.

So `dryv-py compile` reports only what authoring can know locally, such as a temporal point
without a precision. Semantic errors, such as an unbound required HTTP input, come from a
client that compiles and validates together (`dryv validate`): the Engine prefixes each
diagnostic with the file and line where the declaration was authored.

## Development

```bash
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv build
```

Run `bun run typecheck:python` and `bun run check:python-packages` from the repository root
for Pyright, installed-wheel consumers, subprocess capture, package isolation and resources.
See [architecture](../../../../../docs/documentation/concepts/authoring/python-compiler.md) for responsibility boundaries and canonical naming.

## Test organization

Tests group execution, protocol, mapping and integration evidence under `tests/`. Consumer regressions retain their separate environment under `tests/consumers/`. Reusable file inputs stay in fixtures; helpers preserve typed scenario inputs and explicit resource cleanup.
