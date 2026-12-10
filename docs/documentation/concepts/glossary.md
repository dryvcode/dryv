# Glossary

Canonical Dryv vocabulary. The full contracts are in [spec/ir](../reference/ir/README.md).

## Four kinds of term

| Kind                     | Meaning                                         | Example                                          |
| ------------------------ | ----------------------------------------------- | ------------------------------------------------ |
| Canonical concept        | Stable meaning stored in Runtime IR             | `Schema`, `Operation`                            |
| Relationship or facet    | A typed fact that connects or extends a concept | `Operation emits Event`, `Schema facets.storage` |
| Derived context          | Computed by the Engine, never authored twice    | `Event` emitters, effective Schema fields        |
| Generated representation | Something a pack chooses to emit                | DTO, entity, controller, page, SDK method        |

Generated representations never become canonical concepts just because they're common.

## Runtime IR root registries

`DryvIR` (`version: dryv.ir/v1alpha1`) has these registries:

| Term            | Meaning                                                                                                                                                                  |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Group**       | A semantic domain scope. Groups can nest through `parent`. Every ownable declaration names its `group`. It isn't a folder or a service.                                  |
| **Property**    | A reusable value meaning, kept in 9 registries: `primitives`, `enums`, `composites`, `literals`, `unions`, `records`, `tuples`, `generics`, `temporal`.                  |
| **Schema**      | Structured data. It has flat fields, optional single `extends`, `projection`, `facets.storage` and `examples`.                                                           |
| **Expression**  | A named, owned declaration (`group`, optional `feature`, metadata) whose `value` is a bounded, portable computation or condition. It uses _operators_, never operations. |
| **Policy**      | A reusable requirement or decision. It has `context.requires` and `context.provides`, plus an optional `rule` Expression.                                                |
| **Failure**     | A typed failure, with a `code` and an optional payload.                                                                                                                  |
| **Event**       | A business occurrence, with a payload and typed `listeners` (Operation or Workflow).                                                                                     |
| **Operation**   | What happens. It has an optional `role`, optional singular `input` and `output`, `failures`, `emits`, `access`, `execution` and `facets`.                                |
| **View**        | A neutral interaction unit: `context`, `parts` (`present`, `collect`, `invoke`) and local `presentations`.                                                               |
| **Workflow**    | Semantic orchestration: ports, `steps` (`operation`, `workflow`, `wait`, `fork`, `join`), `transitions` and `output_bindings`.                                           |
| **Surface**     | A broad interaction environment: `web`, `mobile`, `desktop`, `cli` or `embedded`.                                                                                        |
| **Feature**     | A named unit inside one Group. Declarations opt in with `feature:` (same group). Those without a feature belong to the group directly.                                   |
| **Application** | Composition: selected Groups, Policies, scope facets (`facets.http.root`) and Surfaces.                                                                                  |

Additional canonical root registries include **Store** (logical persistence identity and execution namespace), **Query** (typed reads or ordered transactional queries) and **Theme** (portable presentation tokens). Their exact contracts are owned by [DryvIR](../../../source/engine/python/engine/src/dryv/engine/contracts/semantic/document.py).

There is **no** root `sources`, `storage`, `exposures` or `presentations` registry. Sources belong to schema fields, storage to `Schema.facets`, transport facets to Operations, and presentations to Views.

## Owned sub-concepts

| Term          | Owner             | Meaning                                                                                                                                                                            |
| ------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Field         | Schema, composite | Flat use of a Property or Schema, or a direct `unknown` or `dynamic` value. Carries `optional`, `nullable`, `array`, `default`, `query`, `policy`, `relation`, `sources` and more. |
| Value port    | Workflow          | An ordered workflow input or output that references one Property or Schema.                                                                                                        |
| Port ref      | Anything          | A typed contract reference to an operation value or workflow port; use the owning contract rather than inventing an array index for an Operation.                                  |
| Facet         | Operation         | Transport reachability, one per kind: `facets.http`, `facets.websocket`, `facets.rpc`, `facets.schedule`.                                                                          |
| Part          | View              | `present` (reads an output port), `collect` (fills an input port), `invoke` (calls an Operation).                                                                                  |
| Presentation  | View              | Binds a View to a Surface.                                                                                                                                                         |
| Storage facet | Schema            | Portable persistence: name, `kind`, `primary_key`, `indexes`.                                                                                                                      |

## Generation terms

| Term                          | Meaning                                                                                            |
| ----------------------------- | -------------------------------------------------------------------------------------------------- |
| Pack                          | A reusable generation definition (`dryv.pack.yaml`) plus its template tree.                        |
| Selection                     | `subject` + optional `filter` + `scope`. Decides which IR items drive templates.                   |
| Scope                         | `each`, `all`, `collects.feature` or `collects.group`. Decides how matches become invocations.     |
| Partition → Invocation → File | Planning levels: the group of subjects, one template instance, and the concrete files it produces. |
| Template Server               | A renderer provider, such as Jinja, Handlebars, Liquid or Mustache.                                |
| Context                       | Typed, demand-driven data projected for a template. It never becomes a second semantic model.      |
| Requirement                   | A context path that a template reads, reported by analysis, e.g. `schema.fields[].name.camel`.     |
| Trace                         | The explanation that links IR, selection, plan, context, render and output.                        |
| Usage                         | The project's `dryv.yaml`: the source, the packs, destinations and build settings.                 |

## Provenance versus sources

- **origin**: where an authored declaration came from in source code (file, line, column).
- **Field source**: where a schema field's values can be obtained (`purpose: value | resolve | options`).

These are different concepts. Never store both in the same field.

## Caution list

Entity, ValueObject, Aggregate, UseCase, Service, Repository, Controller, DTO, Command, Saga and ViewModel aren't canonical roots. They're generated roles or pack conventions. A new root needs stable, independent, language-neutral meaning that existing concepts can't express.

Vocabulary changes are always explicit, one of ADD, REMOVE, RENAME, MERGE, SPLIT or MOVE, and are recorded as a [decision](../../design/decisions/README.md).
