# Generated NestJS API proof

Run `python3 prepare.py --packs-root /path/to/packs --out /tmp/a-fresh-api-proof`, trust and generate the resulting workspace with the local CLI/API, then run `bun install`, `bunx tsc -p tsconfig.json` and `DRYV_MIGRATION_TEST_URL=postgres://... bun test api.test.ts`. Use only a disposable PostgreSQL instance: the proof creates and drops its own `repository_proof` schema.

This proof assembles the official generated NestJS modules with the new generated persistence use case, a project policy resolver and a TypeORM connection factory. It sends real HTTP requests, verifies returned DTOs and rejects invalid calendar dates without timezone conversion. It also checks generated route metadata.
