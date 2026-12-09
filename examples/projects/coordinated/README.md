# Coordinated applications

[Python authoring](contracts/author.py) and [TypeScript authoring](contracts/main.ts) describe equivalent shared Customer/Order contracts, a create projection, an authorization contract, two stores and database/API/web application participation. [Python reporting](contracts/reporting_author.py) and [TypeScript reporting](contracts/reporting.ts) are equivalent independent roots. Registration names and application ownership are explicit.

The database provides CreateOrder and ResolveCustomer. API provides CreateOrder and consumes the database operation; web consumes API. An operational Publication uses an explicit cross-store resolver reference. These declarations do not execute database operations, evaluate policy rules or provide transport implementations.

After `bun run setup`, prepare an unused scratch directory:

```bash
python3 examples/projects/coordinated/prepare.py /tmp/dryv-coordinated
git -C /tmp/dryv-coordinated init -q
git -C /tmp/dryv-coordinated add -A
bun run dryvx trust --root /tmp/dryv-coordinated --yes
bun run dryvx generate --root /tmp/dryv-coordinated --app api --yes
bun run dryvx generate --root /tmp/dryv-coordinated --app web --yes
```

Preparation runs actual Python subprocess capture, validates Runtime IR, checks repeat compilation and compares both Python/TypeScript root digests. The scratch configuration uses captured IR and local copies of the three shared packs. It has no dependency on relative repository paths.

FastAPI emits schema models; Zod emits validation schemas for the selected application. This project deliberately has no HTTP facets, so it does not emit HTTP handlers or clients. Consuming an operation does not fabricate a client implementation or grant database access. The independent reporting root contains no schemas, so its Zod activation may emit only index scaffolding.

PostgreSQL is selected through `migrations.pack`, separately from normal generation. For migration planning/verification use disposable databases, explicitly approve the selected store and configure `MAIN_ADMIN_URL` or `OPERATIONS_ADMIN_URL`. See the [migration guide](../../../docs/guide/applications-stores-and-evolution.md) for backfills, approval and supported mappings. Do not apply migrations to a real database as an example check.

Run `bun sdk/scripts/check-examples.ts coordinated --verify-generated` for typing, compilation/parity and deterministic generation. PostgreSQL pack tests exercise planning and actual Jinja rendering; live database tests require their documented disposable-server prerequisites.
