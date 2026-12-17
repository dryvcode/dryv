# SQLAlchemy Models pack

Generates a Python 3.11+ SQLAlchemy 2.1 declarative persistence package.

Mappings include canonical table/schema names, scalar and JSON columns, primary/composite keys, system-generated integer/UUID keys, indexes/uniqueness, nullability, string lengths, decimal precision and temporal types. Enum fields use SQLAlchemy JSON so canonical string/numeric/boolean enum values remain storage values instead of Python member names.

The current Dryv relation link exposes the target semantic schema/field but not the target schema's storage table/namespace override. Because of that, this pack does **not** invent database `ForeignKey("table.column")` strings. It keeps the scalar FK column authoritative and emits view-only ORM navigation using semantic entity identities. Database FK constraints and lifecycle actions remain an explicit context/migration-pack gap until target storage identity is available.

Defaults, fixed enforcement and database check constraints likewise remain migration/schema concerns when their semantics are not portable at the ORM model layer.

**Provides:** `schema.persistence` and `operation.usecase`.

## Use cases

Bound as `operation.usecase`, each HTTP read becomes `dryv_entities/usecases/<group>_<operation>.py`: an `<Operation>UseCase(sessions)` whose `execute(input, caller)` builds one typed SQLAlchemy query from the read plan (no plan is parsed at runtime) and returns plain dictionaries. `usecases/support.py` holds the shared building blocks. A refusal is a `UseCaseError(status, code, message)`. `caller.trusted` carries what the operation's policies produced; policy-sourced values and record scope on the operation's own record read from it, and a missing or blank value is a 403.

Not rendered (generation fails with a message): full text, summaries over relations, scopes through relations or with alternatives, owner assignment and every write. `tests/fixtures/run.sh` regenerates against a small contract, runs pyright and runs the pytest suites.

Select the target store on the pack activation, for example `store: { $ref: "#/stores/main" }`.

With a local Engine running, run `bun source/sdk/tests/integration/pack-outputs.ts` from the repository root to verify the generated fixture. The suite also uses Go and Python.
