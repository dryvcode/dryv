---
{
  id: DOC-GUIDE-CONCEPTS-USAGE,
  name: "Usage",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-10-10,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/generation/usage,
        ],
    },
}
---

# Usage

Usage connects a real project to IR and packs. It's the simplest tier, and it never defines meaning or generation logic.

## `dryv.yaml`

```yaml
version: dryv/v1alpha1

sources:
  authoring:
    model:
      type: typescript
      path: dryv/contracts
      entrypoint: index.ts
  packs:
    local: { path: dryv/packs }
    nestjs: { package: "@dryv/nestjs", version: "0.6.0" }

destinations:
  ir:
    main: { path: dryv/ir }
  generated: { path: src/_gen }

authoring:
  source: { $ref: "#/sources/authoring/model" }
  destination: { $ref: "#/destinations/ir/main" }

packs:
  api:
    source: { $ref: "#/sources/packs/nestjs" }
    enabled: true
    inputs: { package_name: "@example/api" } # typed by the pack's inputs
    destination: { $ref: "#/destinations/generated" }

build:
  cache: reuse # reuse | refresh | disabled
  default_action: generate # plan | generate
```

See `source/cli/tests/fixtures/core-journey/dryv.yaml` for a working project.

Published package sources use the registry namespace and package name, with an optional exact release version. Pin the version for repeatable builds. Dryv downloads the immutable archive through Platform's registry API and materializes its files for the Engine; local paths and Git sources remain supported.

## Rules

- **Two source modes, one pipeline.** Serialized IR needs no authoring toolchain, which is useful for CI, remote builds and archives. Authored source goes through a Compiler first. After that, the pipeline is identical.
- **Packs are explicit.** A project can see which packs are active, what they need, and where their output goes.
- **Inputs are typed.** Unknown keys, wrong types and missing required inputs fail before planning. There's no free-form `options` or `bindings` map.
- **Plan before writing.** Destinations are logical and project-relative. Dry runs and plans never touch the workspace.
- **No silent overwrites.** Path collisions across templates or packs are errors.
- **Cache mode is separate from writing.** You can force fresh work without applying it.
- **Reproducible.** The IR, packs, versions, inputs and destinations are enough to reproduce the output.
- **Ownership belongs to the pack.** A template file with the `.sf` suffix is a scaffold; everything else is managed. Usage doesn't override it. See [packs](../../reference/general/packs.md#ownership-managed-and-scaffold).
- **Packs compose through `bind`.** A pack that `needs` a slot (such as `schema.validation`) gets it from the pack its activation binds: `bind: { schema.validation: { $ref: '#/packs/dtos' } }`. See [packs](../../reference/general/packs.md#composition-provides-needs-and-bind).
- **`dryv.author.yaml` belongs to the authoring implementation**, not to the user project. `sources.authoring.*.type` names the authoring language (`typescript`, `python`); the Engine maps that to its built-in implementation registry.
