# Usage configuration

`dryv.yaml` connects authored or serialized canonical input to pack activations and destinations. It does not define software meaning or give templates workspace authority. The current document family is `dryv/v1alpha1`; the [JSON schema](../../../../source/schemas/dryv.schema.json) and Engine contracts define its exact accepted shape.

This is Todo's complete configuration without teaching comments:

```yaml
version: dryv/v1alpha1
sources:
  authoring:
    main: { type: typescript, path: contracts, entrypoint: author.ts }
  packs:
    examples: { path: .packs }
authoring:
  source: { $ref: "#/sources/authoring/main" }
destinations:
  api: { path: _generated }
  web: { path: _generated/web }
packs:
  backend:
    source: { $ref: "#/sources/packs/examples", path: backend }
    destination: { $ref: "#/destinations/api" }
  web:
    source: { $ref: "#/sources/packs/examples", path: web }
    destination: { $ref: "#/destinations/web" }
```

The example runner copies packs inside the project before generation. In your own local project, provide real pack resources at the configured path; a path outside the project is rejected. The starter supports local and Git pack sources. Registry package pack sources require external Platform functionality and are rejected by the included starter CLI.

| Section             | Owns                                                             |
| ------------------- | ---------------------------------------------------------------- |
| `sources.authoring` | Language, project path and entrypoint for authored input         |
| `sources.packs`     | Explicit source locations for pack resources                     |
| `authoring`         | Which authored source is active                                  |
| `destinations`      | Named project-relative output locations                          |
| `packs`             | Named activations and their source/destination references        |
| `applications`      | Explicit application-to-source and pack participation, when used |
| `checkpoints`       | Explicit local or repository baseline storage settings           |

Separate destination keys are important when combining backend and web: dependency lists merge by destination key. Two keys can point to one folder, but combining unrelated package-manager dependencies under one key makes their installation actions incompatible.

Store's [complete configuration](../../../../examples/store/dryv.yaml) binds `shop` and `office` to separate outputs from one authored project. See [coordinated applications](../../guides/applications/composition.md).

Pack inputs and bindings must follow their typed contracts; unknown or invalid values fail before planning. Output collisions are errors. A pack owns managed/scaffold classification and action declarations; usage does not make Authoring choose generated paths. `dryv.author.yaml` belongs to an authoring implementation rather than the user's project.

Validate and generate maintained examples through [the example runner](../../guides/applications/running-examples.md). For baseline configuration and its limitations, see [checkpoints and drift](../../guides/applications/checkpoints-and-drift.md).
