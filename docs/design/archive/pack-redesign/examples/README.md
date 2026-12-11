# Pack design examples

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../../../README.md) before implementing or running anything.

These examples are **design fixtures**, not a claim that the current Engine accepts every proposed field.

They intentionally mix:

- currently implemented Dryv concepts;
- locked proposed pack-layout/unit concepts from this folder;
- compact flow-style YAML for small declarative objects;
- `plugins:` instead of renderer `requires:`;
- resource-level `.sf` ownership;
- dynamic-only `output.path`;
- generated-code dependency declarations;
- actions placed last in normal pack manifests;
- grouped command alternatives such as `(pnpm|bun|yarn)`;
- one logical `install` action for runtime/dev dependency scopes;
- ordered `dependencies.args` expansion;
- pack `choose` groups and destination-level selections;
- action-level `extensions` and `after`, with reusable Usage action definitions.

There is no separate `dryv.cmd.yaml` in this design.

## Example packs

| File                                                                      | Layout | Purpose                                  |
| ------------------------------------------------------------------------- | ------ | ---------------------------------------- |
| [dart-api-client](packs/unit/clients/dart-api-client/dryv.pack.yaml)      | unit   | complete mostly-managed Dart API package |
| [flutter-app](packs/unit/frontend/flutter-app/dryv.pack.yaml)             | unit   | editable Flutter application             |
| [nestjs](packs/unit/backend/nestjs/dryv.pack.yaml)                        | unit   | editable NestJS backend                  |
| [typeorm](packs/inject/persistence/typeorm/dryv.pack.yaml)                | inject | persistence files contributed to backend |
| [class-validator](packs/inject/validation/class-validator/dryv.pack.yaml) | inject | validation files contributed to backend  |

## Example project usage

- [fullstack-monorepo.dryv.yaml](projects/fullstack-monorepo.dryv.yaml) — backend + API package + mobile frontend.
- [generated-dart-package.dryv.yaml](projects/generated-dart-package.dryv.yaml) — one generated package used as a managed unit.
- [existing-flutter-project.dryv.yaml](projects/existing-flutter-project.dryv.yaml) — inject generation into a handwritten project without a project pack.
- [project-actions.dryv.yaml](projects/project-actions.dryv.yaml) — reusable project action definitions selected by one code destination.
- [authored-project.dryv.yaml](projects/authored-project.dryv.yaml) — authored source compiled to Runtime IR with optional IR emission.
- [fullstack-monorepo.dryv.lock](projects/fullstack-monorepo.dryv.lock) — conceptual generated lock companion for exact source/pack resolution.

These fixtures use the proposed `dryv.yaml` Usage redesign from [10-dryv-yaml-usage-update.md](../10-dryv-yaml-usage-update.md).

Pack repositories are declared once under `sources.packs`. Serialized IR or authored input is declared under `sources.authoring`. Pack activations reference those sources and typed `destinations.code` entries.

Project commands are defined in the top-level Usage `actions` tree. A code
destination selects them in order and may select pack choice groups with `choose`.

## Expected workspace

See [expected-fullstack-output.md](expected-fullstack-output.md).

## Important review questions

1. Is it obvious which pack owns each project/package root?
2. Is it obvious which packs merely inject files?
3. Is every cross-pack capability dependency explicit in `dryv.yaml`?
4. Can a package be consumed without workspace-relative import hacks?
5. Are project files naturally split between scaffold and managed?
6. Can a pack explain required actions without pretending to know the user's runtime?
7. Can a pack provide useful defaults when a command is naturally known?
8. Can the project replace/select commands per generated unit?
9. Can same-ID actions from several packs batch cleanly?
10. Can the user inspect the exact argv before execution?
