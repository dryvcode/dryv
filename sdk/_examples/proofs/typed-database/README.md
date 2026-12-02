# Typed database proof

`contracts.ts` is the source for joined reads, derived result schemas, a paged envelope with
ordered child collections and counts, and folder create/update/hard-delete/soft-delete.
Its persisted operations bind typed queries or mutations directly. `repositories: true` in the
Axum activation generates SeaORM delegation. The runner contains only process startup and a
fixture policy/principal adapter; it contains no application queries or handwritten repositories.

The proof runs in a scratch directory and disposable PostgreSQL database. Run the code/format
and typechecking gates before the separate tests and live proof. `prepare.py` compiles the real
TypeScript author, validates canonical IR, and renders the existing PostgreSQL migration pack.
It requires the Jinja virtual environment with the Engine sources on `PYTHONPATH`.

```sh
PYTHONPATH=source/engine/python/engine/src uv run --project source/plugins/templating/jinja python sdk/_examples/proofs/typed-database/prepare.py /tmp/dryv-database-proof
# Start the local Engine API and Jinja template server, then generate from the scratch directory.
# The scratch directory's packs are copied from the official packs checkout.
```

After generation, compile `runner/Cargo.toml` with strict Clippy, install `sdk`, and typecheck
`check_consumer.py`. Apply `migration.sql` to the disposable database, seed the reference fixture,
and run the runner with its `DATABASE_URL`. Run `live.py` with `DATABASE_URL` set and the generated
SDK on Python's import path. Never point this fixture at an existing application database.

The runner's `x-test-principal` adapter is for this isolated proof. A production service must
install `Caller` after authenticating its session/token and supply its own `PolicyEvaluator`.
Missing trusted context is denied. Read and write scopes are added conjunctively by generated
repositories. Canonical PostgreSQL migrations own the quoted column names; repositories use
those exact authored names rather than introducing an independent naming strategy.

Supported execution includes scalar foreign-key paths, optional to-one selections, ordered nested
collections, counts with child predicates, literal-prefix matching, deterministic root paging,
create/update/delete, explicit timestamp soft deletion, and returned read projections in the same
transaction. Request patches preserve omission versus explicit null. Generated checks cover text
length/match/email/slug, UUIDs, integers/ranges/multiples, boolean/enum values, instants, nested
request schemas and supported canonical boolean rules. Unknown errors are logged and return a
safe 500. Declared failures have stable codes, explicit HTTP status mappings and generated error
types; SQLSTATE mappings cover null/FK/reference/unique/check/exclusion violations.

Grouped reports, arbitrary computed columns, custom query SQL, cross-store queries, exact decimal
Rust mappings and additional string/temporal formats are outside this delivery. Unsupported
field/check mappings fail generation. Applications still own authentication and policy meaning.

## From a selection to a client

In [contracts.ts](contracts.ts), `Lookup` follows `Value.schemeId` to `Scheme`, checks both
codes, and selects the value's `id`, `code`, `label` and nested `scheme` with `code` and
`title`. `schema.fromQuery(Lookup)` registers `LookupResult`. The Engine derives
`LookupResultScheme` from the nested selection. `LookupValue` binds request fields to
the query parameters and maps a missing result to `record_missing` / HTTP 404.

| Layer      | Generated output                                                                                                                           |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Repository | `DatabaseService::lookup_value` implements `ReferenceReadsService` and executes the plan in `server/src/plans/reference_lookup_value.json` |
| HTTP       | `GET /lookup` extracts the codes and returns `Json<ReferenceLookupResult>`                                                                 |
| Python     | `reference_lookup_value(client, LookupValueInput(...)) -> LookupResult`                                                                    |
