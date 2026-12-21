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

## Narrowing what a pack takes

An activation takes everything its application gives it. `select` keeps only part of that, so an application can stay one real program while several packs each take their share:

```yaml
applications:
  daemon:
    authoring: { $ref: "#/sources/authoring/main" }
    application: { $ref: "#/applications/daemon" }
    packs:
      - { $ref: "#/packs/settings" }
      - { $ref: "#/packs/sqlite" }
packs:
  settings:
    source: { $ref: "#/sources/packs/examples", path: settings }
    destination: { $ref: "#/destinations/settings" }
    select: { role: config }
  sqlite:
    source: { $ref: "#/sources/packs/examples", path: sqlite }
    destination: { $ref: "#/destinations/store" }
    select: { facet: storage }
```

| Key     | Keeps                                                       |
| ------- | ----------------------------------------------------------- |
| `role`  | Declarations with this role                                 |
| `facet` | Schemas stored (`storage`) or operations reachable this way |
| `tags`  | Declarations carrying one of these tags                     |
| `group` | Declarations of these groups; use it when no other key fits |

- Each key takes one value or a list. Any value of a key matches; every key written must match.
- `select` only removes. The pack's own selections and filters still apply.
- Types and rules that a kept declaration refers to (properties, schemas, expressions, policies, failures and events) come with it, without the rest of their group.
- A `select` that matches nothing fails with `usage.select.empty`.
- `group` is written only here. A pack manifest never names a project's groups.

`exclude` takes the same keys and removes what they name:

```yaml
types:
  source: { $ref: "#/sources/packs/examples", path: types }
  destination: { $ref: "#/destinations/types" }
  exclude: { group: [settings, storage] }
```

- With both written, `select` applies first and `exclude` removes from its result.
- An `exclude` that matches nothing fails with `usage.exclude.empty`, so a renamed group cannot leak silently.
- A kept declaration that refers to an excluded type or rule fails with `usage.exclude.referenced`, naming both.

Pack inputs and bindings must follow their typed contracts; unknown or invalid values fail before planning. Output collisions are errors. A pack owns managed/scaffold classification and action declarations; usage does not make Authoring choose generated paths. `dryv.author.yaml` belongs to an authoring implementation rather than the user's project.

Validate and generate maintained examples through [the example runner](../../guides/applications/running-examples.md). For baseline configuration and its limitations, see [checkpoints and drift](../../guides/applications/checkpoints-and-drift.md).
