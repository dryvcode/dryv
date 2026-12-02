# Coordinated applications acceptance project

This sanitized fixture exercises shared application composition without real project data.
`contracts/main.ts` composes database, API and Web from one shared domain group;
`contracts/reporting.ts` remains an independent authoring root. Explicit dotted group names
are stable names, not automatically generated application prefixes.

Acceptance scenarios are delivered incrementally by the numbered tasks in the shared-contract
applications task group:

| Scenario      | Owning task | Expected behavior                                                                    |
| ------------- | ----------- | ------------------------------------------------------------------------------------ |
| Composition   | 02          | Three apps, one shared Customer/Order declaration set; independent reporting root    |
| Participation | 03          | Web consumes API operations without hosting them                                     |
| Selection     | 04          | API-only generation does not write other app outputs                                 |
| Stores        | 05–06       | Main/Operations assignments and typed soft references; invalid foreign keys rejected |
| Approval      | 07–08       | Portable compressed checkpoint records successful formatted output                   |
| Explanation   | 09          | Distinguish contract, generator and workspace changes                                |
| Evolution     | 10–12       | Approved changes produce incremental PostgreSQL migrations with drift protection     |
| Full proof    | 13          | Relocation, partial generation and migrations with existing rows                     |

## Prepare an isolated project

```bash
python3 sdk/_examples/projects/coordinated/prepare.py /tmp/dryv-coordinated-example
cd /tmp/dryv-coordinated-example
dryv validate
dryv plan --app api
dryv generate --app api
dryv generate --app web --with-dependencies
dryv generate --app reporting
dryv generate --store main
dryv checkpoint approve --app api
dryv checkpoint approve --store main
dryv checkpoint status
dryv explain change --baseline approved --app api --diff full
```

The preparer refuses an existing target and copies only sanitized IR/configuration and local
packs. The scratch usage consumes the checked-in canonical snapshots so it is portable without
an authoring toolchain. `contracts/main.ts` and `contracts/reporting.ts` are the equivalent
TypeScript entrypoints: switch the corresponding source to `type: typescript`, `path: contracts`,
and `entrypoint: main.ts` or `reporting.ts` when using the author/compiler packages.

The operation-side pack emits provider/client participation metadata, not working HTTP handlers.
Store-foundation emits separate entity/connection modules. Database business implementations,
network transport and policy evaluation require suitable production packs and application code.
The API has two activations: provided endpoints and consumed database clients. Web consumes API;
reporting uses a separate canonical source. No sharing grants direct database access.

For migration validation create disposable PostgreSQL databases named `dryv_main` and
`dryv_operations`, then set `MAIN_ADMIN_URL` and `OPERATIONS_ADMIN_URL` in the client environment.
Runtime connection names are `MAIN_DATABASE_URL` and `OPERATIONS_DATABASE_URL`.

```bash
dryv migrate plan --store main
dryv migrate generate --store main
# Review the printed release directory and SQL before this command:
dryv migrate apply dryv/migrations/main/<release-id> --store main
dryv migrate status --store main
dryv migrate verify --store main
```

Change `main.ir.yaml`, generate/approve the complete affected store, and plan again to exercise
incremental evolution. Required additions on existing rows require explicit verified backfills.
Use this scratch copy; never point it at a real database. Follow the
[full cookbook](../../../../docs/guide/applications-stores-and-evolution.md) for supported
mapping boundaries, local/repository approval and interrupted-step recovery.

The code/typecheck/formatting phase precedes test and live execution. The task group's final
validation checklist records observed execution; these commands describe intended proofs and
are not a claim that every acceptance scenario has already passed.

Baseline on 2026-11-13 before source edits: 14 selected TypeScript author tests, 11 CLI state tests,
and 38 Python compiler tests passed. Python tests used `UV_CACHE_DIR=/tmp/dryv-uv-cache` because
the default cache is read-only in the implementation environment. Current compiler loaders
originally rejected project roots; group naming originally rejected `api.interfaces`.
