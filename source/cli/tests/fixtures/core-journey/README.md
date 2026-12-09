# Core acceptance journey

This maintained Core journey combines a TypeScript-authored model, read/create/edit/query projections, an Operation scope backed by a Policy-provided user ID, and a small semantic theme with the class-validator, TypeORM, NestJS and Next.js app-router packs. `bun sdk/scripts/test-core-journey.ts` requires a running local Dryv API (no key) and connected Template Servers. It creates a clean temporary Git workspace, verifies the YAML/JSON/JSONL downloads from `dryv build` and an independent JSON export from `dryv ir build`, generates both applications, starts the generated NestJS controller with a deterministic in-memory service and explicit scope resolver, and calls create, update, detail and list endpoints through the generated Next.js operation client. The in-memory service applies trusted scope and ordinary filters conjunctively for list/detail/update/delete; request tests reject the exposed query alias, reject out-of-scope record IDs, and fail closed when the resolver value is absent. Its update operation consumes the edit projection; tests also verify that fields excluded by that projection are rejected by request validation. It then edits a project-owned scaffold, changes a field constraint and semantic theme meaning in the author source, rebuilds and regenerates, and verifies preservation, changed-artifact causes and deterministic explainability. An invalid author build must leave the last good Runtime IR intact; restoring the source proves build and generation recover.

The fixture exercises generated HTTP routes and client calls without a database. It declares a system-selected dark theme mode, and the generated Next.js app emits the mode's semantic role override in a CSS media rule while retaining the base values. Its authored source is the meaning authority; `dryv build` emits the canonical IR consumed by the packs. The fixture does not turn framework routes, React components, database entities or filesystem behavior into Runtime IR meaning.

## Current regression status

After relocation, generation and both generated HTTP runtime tests pass. The retained
journey currently stops at the explanation assertion: the changed DTO has a
context cause, but the explanation omits the expected
`#/properties/primitives/core.DisplayName` semantic cause. This cleanup preserves the
assertion; it does not weaken the check or change Engine explanation semantics.
