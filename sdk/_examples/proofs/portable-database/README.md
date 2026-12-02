# Portable database contract proof

This proof reuses the exact canonical execution fixture used by the PostgreSQL and MongoDB
reference runtimes. `prepare.py` generates the existing official Python SDK through the real
Engine and local Jinja renderer twice and rejects byte differences. It writes only the caller's
scratch directory. `custom_consumer.py` implements a typed custom operation with those generated
contracts; its source remains separate from canonical semantics and native database execution.

Use the Jinja package environment with Engine/API/Jinja source packages on Python's import path.
Pass an owned temporary output directory to prepare, compile the generated package and run the
consumer with its `sdk/src` on Python's import path. The official packs checkout is read-only at
`../packs`. This proof complements generated TypeScript runtime checks and the disposable live
PostgreSQL/MongoDB suites; no application output or database is regenerated here.

The same entry point also renders the PostgreSQL and MongoDB object packs twice using the
shared nested relationship/count query as both a view and a materialized result. Compile the
outputs with the explicit `#dryv-persistence` and `#dryv-mongodb` aliases pointing at their selected
runtimes. Typed `satisfies` exports prevent untyped literals from bypassing adapter contracts.

When using migration-owned PostgreSQL foundations, configure the persistence/object adapter's
physical naming option consistently with that migration pack. This fixture uses authored column
names (`parentId`) and explicitly disables snake-case lookup in the relationship proof. Physical
naming is deployment configuration, not an inferred rewrite of the canonical relationship.
