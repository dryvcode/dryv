# Dryv examples

Examples are grouped by the layer they demonstrate.

```text
sdk/_examples/
├── ir/        # canonical Runtime IR examples
├── packs/     # reusable template-pack design examples
└── projects/  # real-project-shaped Dryv usage examples
```

## Pack examples

This directory is the maintained pack collection for the Dryv repository. Reusable pack examples live under `packs/<name>`; each pack declares its manifest in `dryv.pack.yaml` and keeps generation fixtures under `tests/`. Example projects may use these local paths for repository checks and pin the repository revision when sharing a reproducible project. This inventory is not a claim about a separate external packs repository.

- `packs/nestjs`: NestJS controllers, abstract service contracts and `Module.register(Implementation)` per feature with HTTP operations. It needs `schema.validation` (class-validator DTOs are validated by Nest's `ValidationPipe`; zod and Joi schemas go through a generated `SchemaValidationPipe`) and optionally `schema.persistence` (entities registered with `TypeOrmModule.forFeature`).
- `packs/fastapi-backend`: Pydantic models plus, per HTTP feature, an abstract service and a router factory. The project supplies services, app and persistence.
- `packs/typeorm`: TypeORM entities for `entity`-role schemas, with typed columns, indexes, `@Check`s from invariants and both sides of relations. Provides `schema.persistence`.
- `packs/class-validator`: a DTO class per schema with class-validator decorators for formats, lengths, patterns, ranges, enums, nesting, arrays and invariants. Provides `schema.validation` and `schema.types`.
- `packs/zod`: a zod schema and inferred type per schema, with `.superRefine` for invariants. Provides `schema.validation`.
- `packs/joi`: a Joi schema per schema, with `Joi.ref` and `.custom` for invariants. Provides `schema.validation`.
- `packs/dart-client-sdk`: a typed Dart client with JSON models, enums with wire values, and one API class per feature for operations with an `http` facet. Clients call a small `DryvTransport` interface; [pack README](packs/dart-client-sdk/README.md) records current response typing and validation limits.
- `packs/flutter-app-router`: a Flutter Material application shell with Application-derived initial destination, View page, HTTP list/create interactions, generated Dart models and semantic light/dark ThemeData. The fixture is Tested with format, analyzer and widget checks; update interactions, generic response adaptation and a live backend/device build are not yet demonstrated.

These packs render against the flagship IR in `ir/` or a maintained project fixture, and Engine tests plan each reusable pack with canonical meaning. To see real output, render a pack through the CLI as `packs/fastapi-backend/README.md` shows; the FastAPI output passes its generated tests, the NestJS output typechecks against `@nestjs/common`, the Dart client output passes `dart analyze`, and the Flutter app output passes formatter, analyzer and widget checks. See each pack README for its limits.

## Project examples

- `projects/quickstart`: the smallest project; validate and plan it through the Engine API without a CLI.
- `projects/core-journey`: a full journey from contracts to a generated application.
- `projects/rpc-daemon`: Operations exposed as JSON-RPC methods (`facets.rpc`); a local pack lists each method with its params, result, failures and notifications.
- `projects/coordinated`: shared application composition, stores and approved evolution.

Check pack fixtures, examples and generated output from the repository root with:

```bash
bun run check:examples
```

The lower-level `sdk/scripts/check-examples.ts` script accepts project names for focused checks.

Pack fixture generation uses the Dryv API. When no API responds at the default local URL, `sdk/scripts/test-pack.ts` starts a throwaway one (no database, no key), then stops it during cleanup. For another running API, provide `DRYV_API_URL`; the runner does not start a second server for a caller-configured URL.

## Runtime IR examples

`ir/dryv.ir.yaml` is the flagship `dryv.ir/v1alpha1` document. It uses the current IR throughout: roles on schemas, operations, policies, events, views and workflows; tags; named ports; operation facets (`http`, `websocket`, `schedule`; `projects/rpc-daemon` shows `rpc`); a projected request schema; and an application HTTP root.

## Authoring design proofs

- [Python collaboration preview](proofs/python-authoring-collaboration/README.md): review schema classes, typed builders, explicit storage and relations, a related-data read, policy context, and a transaction before refactoring the production SDK.
