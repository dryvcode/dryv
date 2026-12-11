# Usage

Usage connects a real project to IR and packs. It's the simplest tier, and it never defines meaning or generation logic.

## `dryv.yaml`

Use [the current usage reference](../../reference/configuration/usage.md) for a complete local Todo configuration and its section meanings. The [actual Todo file](../../../../examples/todo/dryv.yaml) selects TypeScript authoring plus backend and web packs copied inside the project by the example runner.

The included starter CLI supports local and Git pack sources. It rejects registry package sources, which require external Platform functionality. Examples need no account, token or registry.

## Rules

- **Two source modes, one pipeline.** Serialized IR needs no authoring toolchain, which is useful for CI, remote builds and archives. Authored source goes through a Compiler first. After that, the pipeline is identical.
- **Packs are explicit.** A project can see which packs are active, what they need, and where their output goes.
- **Inputs are typed.** Unknown keys, wrong types and missing required inputs fail before planning. There's no free-form `options` or `bindings` map.
- **Plan before writing.** Destinations are logical and project-relative. Dry runs and plans never touch the workspace.
- **No silent overwrites.** Path collisions across templates or packs are errors.
- **Cache mode is separate from writing.** You can force fresh work without applying it.
- **Reproducible.** The IR, packs, versions, inputs and destinations are enough to reproduce the output.
- **Ownership belongs to the pack.** A template file with the `.sf` suffix is a scaffold; everything else is managed. Usage doesn't override it. See [packs](../../reference/packs/manifest.md#ownership-managed-and-scaffold).
- **Packs compose through `bind`.** A pack that `needs` a slot (such as `schema.validation`) gets it from the pack its activation binds: `bind: { schema.validation: { $ref: '#/packs/dtos' } }`. See [packs](../../reference/packs/manifest.md#composition-provides-needs-and-bind).
- **`dryv.author.yaml` belongs to the authoring implementation**, not to the user project. `sources.authoring.*.type` names the authoring language (`typescript`, `python`); the Engine maps that to its built-in implementation registry.
