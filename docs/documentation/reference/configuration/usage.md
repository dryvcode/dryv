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

## Checking production delivery

Add a local source such as `project: { path: dryv/packs }` to `sources.packs`.
Each child pack has a `dryv.pack.yaml` manifest. Select a child by source and
path, choose its destination, and list the activation under the application.
Keep the application’s public operations in its authored `provides` set.

Set `production: true` on the application and its executing backend. Set
`verifier: { $ref: "#/packs/checks" }` on the application, replacing `checks`
with a selected testing pack. Select every required execution facet. A server
that only emits RPC dispatch must bind `operation.implementation` to a managed
service symbol for each required operation. A missing provider, owner, binding
or verifier blocks planning. Workflow workers and relays require separate proof
and are currently refused in this strict application profile. Generate the
complete production chain when checking delivery.

An application pack can emit `{{ pack.delivery.document }}` with Jinja.
Use `pack.delivery.schema_document` to decode the inventory. Check each
responsibility's identity, owner, dependencies, guarantees, facts and obligations.
A plan describes required work. A trusted runner must separately approve the
binding and environment, fingerprint implementation dependencies and independent
tests, and observe the reviewed scenarios before accepting the operation.
Keep expected outcomes outside the implementation’s control. A new failure
needs an independent triggering case. Recheck the composed operation even if
all component tests pass. Missing or stale evidence blocks acceptance.

The `axum-mixed` and `sqlite-pack` projects under `source/sdk/tests/fixtures/projects`
exercise local pack discovery, HTTP and RPC delegation. From the Engine Python
package, run `python -m tests.modules.generation.verify_adapter` with its test
environment, Bun and Cargo to see an implementation change, a stale contract,
a compatibility diagnostic and a behavior failure.

In a trusted Python runner, call
`dryv.engine.modules.generation.verification.assess_delivery` with the
complete planner inventory and three mappings keyed by responsibility ID.
Provide independently approved profiles, current input fingerprints and
observed runs. Only `verified` permits acceptance. Keep the plan and profile
store under reviewer control. The function checks coverage and freshness.
It cannot authenticate runner observations or discover omitted helper files.

### Sharing a read with a worker

An application with production coverage can add a direct consumer of an
existing generated HTTP read. List both the service and repository packs
under the same application. Add this entry to the application activation.

```yaml
workers:
  - operation: { $ref: "#/operations/shelf.Stats" }
    service: { $ref: "#/packs/services" }
```

Export a managed `operation.usecase` symbol from the service pack. Bind
its `operation.implementation` to a separate local repository pack with
a managed export for that read. The `axum-mixed` fixture passes the
repository explicitly to the service and calls the generated execution
trait from the repository. The `WORKER` inventory links those owners to
the shared executor and the application verifier. Missing exports,
duplicates and delegation back to the same pack fail planning. This
profile covers direct reads. It supplies no scheduler or durable queue.

Run `python -m tests.modules.generation.verify_reader` from the Engine test
environment with a local Engine, Cargo and Bun for a complete RPC example.
It checks the approved delegate, server, client and verification identities,
executes the pinned SQLite oracle against a fresh database, and rechecks
all inputs. It conservatively treats the whole package as a dependency.
Only a reviewed change to the expected checks can approve a new oracle.
