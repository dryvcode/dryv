---
{
  id: DOC-REFERENCE-GENERAL-ACTIONS,
  name: "Generation actions",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-10-04,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/generation/actions.py,
          source/engine/python/engine/src/dryv/engine/modules/generation/action_resolution.py,
          source/apps/cli/src/workspace/actions.ts,
          source/schemas/dryv.pack.schema.json,
          source/schemas/dryv.schema.json,
        ],
    },
}
---

# Generation actions

Packs and Usage declare a flat top-level `actions` registry keyed by action ID.
Each action states its `stage` as `files` or `final`. Code destinations select
Usage actions with an ordered list of `$ref` entries. The Engine merges
pack requirements with selected project implementations, resolves exact argv,
and never runs a process. The Client executes those argv arrays without a shell.

```yaml
commands:
  - id: clean-imports
    # prettier-ignore
    run: [bun, x, biome, lint, --write, --unsafe, --only=correctness/noUnusedImports, $(files)]
  - id: prettier-ts
    # prettier-ignore
    run: [bun, x, prettier, --write, $(files)]
  - id: check-types
    # prettier-ignore
    run: [bun, x, tsc, --noEmit]

actions:
  imports:
    stage: files
    extensions: [.ts]
    commands: [clean-imports]
  format:
    stage: files
    extensions: [.ts]
    commands: [prettier-ts]
  typecheck:
    stage: final
    commands: [check-types]

destinations:
  modules:
    path: src/modules
    actions:
      - { $ref: "#/actions/imports" }
      - { $ref: "#/actions/format" }
      - { $ref: "#/actions/typecheck" }
  types:
    path: src/types
    actions:
      - { $ref: "#/actions/format" }
```

Project `commands` is a list of reusable argv declarations with unique lower-kebab-case IDs.
Actions reference these IDs as strings; inline `{run: [...]}` entries remain supported and may
be mixed with references. Every reference is checked, including actions not selected by a
destination. Missing/duplicate IDs and `$(files)` in resolved final actions are rejected.
Commands execute as argv without a shell; registry lookup does not change file substitution,
optional flags, candidate selection, dependency spelling or action ordering. A registry ID is
only a lookup key. Existing inline command `id` values still name executable candidates.

Each `commands` list retains the existing alternative-candidate semantics. To run two tools
in sequence, declare two ordered actions. Pack commands remain inline and cannot refer to a
project registry. `# prettier-ignore` immediately above `run` preserves a one-line argv array
when Prettier formats the project file. CLI configuration writes keep these registry arrays
compact and include that directive automatically.

`dryv action add clean-imports-typescript` (or `-python`, `-go`, `-dart`) adds a reusable command and ready-made cleanup action to `dryv.yaml` and puts it first on every code destination. See the website guide "Clean up generated code".

Action selections always use exact `$ref` entries to `#/actions/<id>`. The list
preserves order within each stage. All `files` actions run before generated
files are applied; `final` actions run afterward. `after` remains available for
constraints that must survive action composition.

Grouped argv positions expand by zipping, never by Cartesian product. Each
expanded command candidate is selected through a declared `choose` group; the
first option is the default. Dryv does not inspect installed tools or lockfiles
to choose. `$(files)` becomes separate argv items. Dependency requirements are
merged by destination and scope, with conflicts reported during generation.

Pack dependencies may use `"*"` when the pack requires a tool but does not
constrain its version. A specific version wins over `"*"` when requirements
merge; differing specific strings conflict without range parsing. An install
action must state both formats explicitly:

```yaml
dependencies:
  dev: { prettier: "*" }
actions:
  install:
    stage: final
    dependencies:
      args:
        - dev: { bun: [--dev] }
        - { pinned: "$(name)@$(version)", any: "$(name)" }
    commands:
      - run: [bun, add]
```

Here `prettier: "*"` becomes `bun add --dev prettier`, not `prettier@*`.
A plain `$(name)@$(version)` argument rejects `"*"` with an action-resolution
error. Package and project packs that own a manifest normally keep its initial
dependencies static in that manifest; inject packs declare dependencies to
contribute requirements to an existing unit.

The Client stages text artifacts under `<workspace.path>/staging` (default `dryv/staging`), skips existing scaffolds, runs `files` actions, then compares and writes output. `final` actions run from the destination directory. `dryv generate --no-actions` skips both stages. Scaffold resources use `.sf` before the renderer extension and are never overwritten after creation.
