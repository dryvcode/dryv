# Expected full-stack output

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../../../README.md) before implementing or running anything.

Given [fullstack-monorepo.dryv.yaml](projects/fullstack-monorepo.dryv.yaml), the workspace should conceptually resolve into three generated units.

```text
shop/
├── dryv.yaml
├── dryv.lock
├── dryv.ir.yaml
│
├── apps/
│   ├── backend/                         PROJECT UNIT
│   │   ├── package.json                 scaffold — NestJS project pack
│   │   ├── tsconfig.json                scaffold — NestJS project pack
│   │   └── src/
│   │       ├── main.ts                  scaffold — NestJS project pack
│   │       └── generated/
│   │           ├── controllers/         managed — NestJS project pack
│   │           ├── entities/            managed — TypeORM inject pack
│   │           └── dto/                 managed — validation inject pack
│   │
│   └── mobile/                          PROJECT UNIT
│       ├── pubspec.yaml                 scaffold — Flutter project pack
│       └── lib/
│           ├── main.dart                scaffold — Flutter project pack
│           ├── features/                scaffold screens
│           └── generated/
│               └── operations/          managed adapters to operation.client
│
└── packages/
    └── shop_api/                  PACKAGE UNIT
        ├── pubspec.yaml                 managed — Dart API package pack
        ├── analysis_options.yaml        managed
        └── lib/
            ├── api.dart                 managed public export library
            └── src/
                ├── models/              managed
                └── operations/          managed, provides operation.client
```

## Capability graph

```text
TypeORM inject
  provides schema.persistence
        │
        ▼
NestJS project
  needs schema.persistence

Validation inject
  provides schema.validation
        │
        ▼
NestJS project
  needs schema.validation

Dart API package
  provides operation.client
        │
        ▼
Flutter project
  needs operation.client
```

## Unit action resolution

### Backend application

Contributors:

- NestJS project pack
- TypeORM inject pack
- class-validator inject pack

All three request compatible `format` and/or `install` actions.

The unit merges dependencies by scope before `install`:

```text
runtime:
  @nestjs/common ^11
  @nestjs/core ^11
  rxjs ^7
  reflect-metadata ^0.2
  typeorm ^0.3
  class-validator ^0.14
  class-transformer ^0.5

dev:
  prettier ^3
  typescript ^5.8
```

The logical action plan is:

```text
files:
  format                 # one compatible action; each pack filters its own files by extensions before union

final:
  install                # one logical action; runtime/dev scopes may produce separate argv
  typecheck
```

The backend destination explicitly chooses:

```yaml
choose:
  js.package_manager: pnpm
```

The conceptual resolved `install` action produces:

```text
pnpm add @nestjs/common@^11 @nestjs/core@^11 class-transformer@^0.5 class-validator@^0.14 reflect-metadata@^0.2 rxjs@^7 typeorm@^0.3
pnpm add -D prettier@^3 typescript@^5.8
```

Both argv lines belong to the same logical `install` action. `dev` is a dependency scope, not an `install-dev` action.

The package-manager choice is project environment knowledge. Dryv does not infer pnpm from PATH or lockfiles.

### `packages/shop_api`

Contributor:

- Dart API package pack

Its `pubspec.yaml` is managed and already renders the merged package dependencies.

The logical action plan is:

```text
files:
  format

final:
  install          # dart pub get; no dependency argv expansion
  build-runner     # json_serializable companion generation
  analyze
```

The generated `*.g.dart` files belong to the external Dart generator, not to Dryv templates.

### Mobile application

Contributor:

- Flutter project pack

The logical action plan is:

```text
files:
  format

final:
  install          # flutter pub get
  analyze
```

The Flutter project consumes the bound Dart API package through package-aware planning/context rather than workspace-relative source imports.

## Usage wiring

The usage file declares the shared pack repository once under `sources.packs.dryv`, declares serialized IR under `sources.authoring.ir`, and each activation references those entries. Code destinations are typed under `destinations.code`.

## Project command authority

Command choices and overrides are destination-scoped:

```yaml
destinations:
  code:
    backend:
      path: apps/backend
      choose: { js.package_manager: pnpm }

    api-client:
      path: packages/shop_api
      choose: { dart.sdk: dart }

    mobile:
      path: apps/mobile
```

This keeps environment policy with the generated unit where commands actually run.

A destination may also replace an action while inheriting pack semantics:

```yaml
destinations:
  code:
    backend:
      path: apps/backend
      choose: { js.package_manager: pnpm }

      actions:
        files:
          format:
            commands:
              - run: [pnpm, exec, biome, format, --write, $(files)]

        final:
          install:
            commands:
              - run: [pnpm, add, --save-exact]

          typecheck:
            disable: true
```

If the merged `format` action already filters `.ts` files, changing only its command preserves that filter.

If the merged `install` action already declares ordered `dependencies.args`, changing only its command preserves that dependency expansion and its runtime/dev scope behavior.

This allows one workspace to use different environments without global command policy:

```text
apps/backend             -> pnpm
packages/shop_api  -> dart
apps/mobile              -> flutter
```

## Ownership behavior on later generation

Package unit:

```text
Dryv may rewrite/remove managed package files as Runtime IR changes.
```

Project units:

```text
scaffold files:
  created only when missing
  then owned by the developer

managed files:
  kept synchronized with Runtime IR
```

This remains the main behavioral distinction between a generated package and an editable project while both remain normal Dryv pack activations.

## Reproducibility companion

The proposed Usage redesign keeps human-readable source refs in `dryv.yaml` and exact resolution in generated `dryv.lock`.

For this example:

```text
dryv.yaml
  sources.packs.dryv.ref = develop

dryv.lock
  sources.packs.dryv.commit = <resolved commit>
  packs.*.digest = <resolved content digest>
```

The lock does not change Runtime IR or pack semantics. It records the exact project inputs needed for reproducible generation.
