# Pack design decisions and examples

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../../README.md) before implementing or running anything.

This directory preserves the approved pack-design decisions, design detail,
implementation plan, and illustrative examples. It is permanent design evidence,
not a claim that every proposal is implemented. For implemented contracts, start
with [pack design](../../../documentation/reference/packs/contracts.md), [packs](../../../documentation/reference/packs/manifest.md), and
[actions](../../../documentation/reference/configuration/actions.md).

The locked decisions and approved answers in `06-open-questions.md` remain the
design authority for unfinished work. Examples here are design examples, not executable
proof packs; use `examples/packs` and `../packs` for running packs.

The Canonical Runtime IR remains the only semantic authority. All contracts remain on `v1alpha1`. Do not introduce `v1alpha2`.

## Goal

Make Dryv packs easy to reason about when a workspace contains:

- complete editable applications;
- generated reusable packages;
- injectable generated fragments;
- several projects and packages in one workspace;
- capability relationships such as a frontend consuming an operation client;
- generated-code dependencies;
- formatting, dependency installation, code generation and verification around generation.

## Proposed vocabulary

A pack has one runtime layout:

- `inject` — contributes artifacts into an existing generated or handwritten unit;
- `unit` — establishes a generated unit root; it may represent a reusable package, an application, a test collection, documentation output, or another root-owned generated unit.

`inject` is the default when `layout` is omitted. Non-default layouts are scalar:

```yaml
layout: unit
```

A **pack** is always a reusable generator and is described by `dryv.pack.yaml`.

A **usage composition** is the user's actual project setup and is described by one `dryv.yaml`.

Pack design now requires a corresponding Usage-tier redesign: shared source declarations, typed IR/code destinations, explicit authoring wiring, pack activations by reference, and destination-scoped environment/action policy. See [dryv.yaml usage update](10-dryv-yaml-usage-update.md).

A **starter/recipe** may provide an initial `dryv.yaml`, but it is not a pack and is never loaded recursively by another pack.

## Core rule

```text
PACK
declares what it generates, its dependencies and the actions generation needs.
It may provide concrete command candidates when it can do so safely.

dryv.yaml
declares reusable sources and typed destinations,
selects the authoring/IR input,
activates packs by reference,
and keeps environment/action policy on code destinations.

ENGINE
merges dependencies and actions, resolves commands and builds an explainable plan.

CLIENT
owns the real environment and executes approved argv.
```

No pack secretly activates another pack. Dryv does not guess a user's package manager from the machine.

## Action model at a glance

Actions live directly in `dryv.pack.yaml` as a flat registry keyed by action ID; each action declares its `stage`, and normal pack documents place `actions` last.

Small declarative objects prefer compact YAML:

```yaml
plugins:
  - { name: handlebars, extensions: [.hbs] }

inputs:
  package_name: { type: string, required: true }

needs:
  schema.validation: required
  schema.persistence: required
```

Related commands may share a pack choice group:

```yaml
choose:
  js.package_manager: { options: [pnpm, npm, bun, yarn] }

actions:
  format:
    stage: files
    extensions: [.ts]
    commands:
      - run: [(pnpm|yarn), exec, prettier, --write, $(files)]
      - run: [npm, exec, --, prettier, --write, $(files)]
      - run: [bun, x, prettier, --write, $(files)]

  install:
    stage: final
    dependencies:
      args:
        - dev: { (pnpm|yarn): [-D], bun: [--dev], npm: [--save-dev] }
        - $(name)@$(version)
    commands:
      - run: [(pnpm|bun|yarn), add]
      - run: [npm, install]

  typecheck:
    stage: final
    after: [install]
    commands:
      - run: [(pnpm|yarn), exec, tsc, --noEmit]
      - run: [npm, exec, --, tsc, --noEmit]
      - run: [bun, x, tsc, --noEmit]
```

Grouped alternatives are authoring compression only. Dryv expands them into ordinary explicit command candidates before choice resolution and tracing.

`install` is one logical action. `runtime` and `dev` are dependency scopes, so there is no separate `install-dev` action. One logical install may produce one invocation per non-empty dependency scope.

Known action IDs such as `format`, `install`, `typecheck`, `analyze`, `test` and `build` may use Dryv-provided human labels. Packs may define custom action IDs and provide `name`/`description` when explanation is needed.

There is **no separate `dryv.cmd.yaml`** and no hidden Dryv command recipe.

Usage selects shared project actions at the code destination:

```yaml
actions:
  format:
    stage: files
    commands:
      - run: [bun, x, prettier, --write, $(files)]
destinations:
  backend:
    path: apps/backend
    choose: { js.package_manager: pnpm }
    actions:
      - { $ref: "#/actions/format" }
```

The top-level Usage action tree defines reusable commands; destinations select
them in order. The design documents below retain older destination-override
exploration as historical context, but that is not the current Usage contract.

## Proposed packs repository organization

```text
packs/
└── <layout>/
    └── <purpose>/
        └── <name>/
            ├── dryv.pack.yaml
            ├── templates/
            ├── tests/
            └── README.md
```

The folder path is organizational only. The manifest remains authoritative.

## Documents

0. [Locked decisions](00-locked-decisions.md)
1. [Core model](01-core-model.md)
2. [Layouts and generated units](02-layouts-and-units.md)
3. [Composition and capability bindings](03-composition-and-bindings.md)
4. [Actions and commands](04-actions-and-commands.md)
5. [Starters, recipes and ownership](05-starters-recipes-and-ownership.md)
6. [Open questions before implementation](06-open-questions.md)
7. [Template filesystem](07-template-filesystem.md)
8. [Action and command schema](08-action-command-schema.md)
9. [Action resolution](09-action-resolution.md)
10. [dryv.yaml usage update](10-dryv-yaml-usage-update.md)
11. [Examples](examples/README.md)

## Implementation status

Implemented: manifest `plugins` and scalar `layout`, `.sf` resource ownership,
typed Usage sources and destinations, explicit authoring and pack references,
pack actions, project action definitions with ordered destination selections,
exact argv execution, and grouped command expansion.

Still design or partial: complete generated-unit composition and package
addressing, all public-pack package/project proofs, and `dryv.lock` generation
and stale-file reporting. The examples in this directory are not evidence of
those features working end to end.
