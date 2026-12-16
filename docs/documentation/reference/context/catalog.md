# Context Variable Catalogue

This is the pack-author index for renderer-facing context paths.

It is intentionally organized by root and nested collection. The subject files remain the authoritative contract pages; this page helps a template author find the right path quickly.

## Always Available Metadata

| Path                       | Type                                                   | Contract                                                |
| -------------------------- | ------------------------------------------------------ | ------------------------------------------------------- |
| `application`              | `ApplicationContext`                                   | [metadata/application.md](metadata/application.md)      |
| `application.name`         | [`NameContext`](shared/name.md)                        | Active application name.                                |
| `application.description`  | `string\|null`                                         | Application description.                                |
| `application.tags`         | `string[]`                                             | Application tags.                                       |
| `application.explanations` | [`ExplanationContext[]`](shared/explanation.md)        | Advisory metadata.                                      |
| `application.group`        | [`SemanticLinkContext\|null`](shared/semantic-link.md) | Optional root/owning group link.                        |
| `file`                     | `FileContext`                                          | [metadata/file.md](metadata/file.md)                    |
| `file.path`                | `FilePathContext`                                      | Planned output path metadata.                           |
| `file.symbol`              | `string\|null`                                         | Single generated symbol when the template declares one. |
| `file.symbols`             | `map<string,string>`                                   | Named generated symbols.                                |
| `file.dependencies[]`      | `GeneratedArtifactReferenceContext[]`                  | Planned generated dependencies.                         |
| `file.exports[]`           | `GeneratedArtifactReferenceContext[]`                  | Planned generated exports.                              |
| `pack`                     | `PackContext`                                          | [metadata/pack.md](metadata/pack.md)                    |

## Scope Metadata

| Path            | Type                                                   | Contract                                                                                  |
| --------------- | ------------------------------------------------------ | ----------------------------------------------------------------------------------------- |
| `group`         | `GroupContext`                                         | [metadata/group.md](metadata/group.md), available for group or feature collection scopes. |
| `group.name`    | [`NameContext`](shared/name.md)                        | Group identity and naming variants.                                                       |
| `group.parent`  | [`SemanticLinkContext\|null`](shared/semantic-link.md) | Parent group link.                                                                        |
| `feature`       | `FeatureContext`                                       | [metadata/feature.md](metadata/feature.md), available for feature collection scopes.      |
| `feature.name`  | [`NameContext`](shared/name.md)                        | Feature identity and naming variants.                                                     |
| `feature.group` | [`SemanticLinkContext`](shared/semantic-link.md)       | Owning group link.                                                                        |

## Selection Roots

| Selection            | Each root            | All root                  | Contract                                         |
| -------------------- | -------------------- | ------------------------- | ------------------------------------------------ |
| `schema`             | `schema`             | `schemas[]`               | [schema.md](schema.md)                           |
| `property.primitive` | `property.primitive` | `properties.primitives[]` | [property.primitive.md](properties/primitive.md) |
| `property.enum`      | `property.enum`      | `properties.enums[]`      | [property.enum.md](properties/enum.md)           |
| `property.composite` | `property.composite` | `properties.composites[]` | [property.composite.md](properties/composite.md) |
| `property.literal`   | `property.literal`   | `properties.literals[]`   | [property.literal.md](properties/literal.md)     |
| `property.union`     | `property.union`     | `properties.unions[]`     | [property.union.md](properties/union.md)         |
| `property.record`    | `property.record`    | `properties.records[]`    | [property.record.md](properties/record.md)       |
| `property.tuple`     | `property.tuple`     | `properties.tuples[]`     | [property.tuple.md](properties/tuple.md)         |
| `property.generic`   | `property.generic`   | `properties.generics[]`   | [property.generic.md](properties/generic.md)     |
| `property.temporal`  | `property.temporal`  | `properties.temporals[]`  | [property.temporal.md](properties/temporal.md)   |
| `operation`          | `operation`          | `operations[]`            | [operation.md](operation.md)                     |
| `event`              | `event`              | `events[]`                | [event.md](event.md)                             |
| `failure`            | `failure`            | `failures[]`              | [failure.md](failure.md)                         |
| `policy`             | `policy`             | `policies[]`              | [policy.md](policy.md)                           |
| `expression`         | `expression`         | `expressions[]`           | [expression.md](expression.md)                   |
| `workflow`           | `workflow`           | `workflows[]`             | [workflow.md](workflow.md)                       |
| `view`               | `view`               | `views[]`                 | [view.md](views/view.md)                         |
| `view.part`          | `view.part`          | `views.parts[]`           | [view.part.md](views/part.md)                    |
| `surface`            | `surface`            | `surfaces[]`              | [surface.md](views/surface.md)                   |

## Common Subject Fields

Most selectable subjects expose these paths:

| Path suffix     | Type                                                   | Contract                                        |
| --------------- | ------------------------------------------------------ | ----------------------------------------------- |
| `.id`           | `string`                                               | Opaque semantic identity.                       |
| `.name`         | [`NameContext`](shared/name.md)                        | Semantic naming variants.                       |
| `.description`  | `string\|null`                                         | Human description.                              |
| `.tags`         | `string[]`                                             | Semantic tags.                                  |
| `.explanations` | [`ExplanationContext[]`](shared/explanation.md)        | Advisory notes.                                 |
| `.group`        | [`SemanticLinkContext\|null`](shared/semantic-link.md) | Owning group link.                              |
| `.feature`      | [`SemanticLinkContext\|null`](shared/semantic-link.md) | Canonical owning feature link.                  |
| `.lifecycle`    | [`LifecycleContext`](shared/lifecycle.md)              | Deprecation/removal metadata, where applicable. |

## Schema Paths

| Path                                 | Type                                               |
| ------------------------------------ | -------------------------------------------------- |
| `schema.name`                        | [`NameContext`](shared/name.md)                    |
| `schema.extends`                     | `SchemaContext\|null`                              |
| `schema.source`                      | `SchemaSourceContext\|null`                        |
| `schema.fields[]`                    | `SchemaFieldContext[]`                             |
| `schema.fields[].name`               | [`NameContext`](shared/name.md)                    |
| `schema.fields[].renamed_from`       | `NameContext\|null`                                |
| `schema.fields[].value`              | [`SemanticValueContext`](shared/semantic-value.md) |
| `schema.fields[].tags`               | `string[]`                                         |
| `schema.fields[].explanations`       | [`ExplanationContext[]`](shared/explanation.md)    |
| `schema.fields[].optional`           | `boolean`                                          |
| `schema.fields[].nullable`           | `boolean`                                          |
| `schema.fields[].array`              | `ArrayBoundsContext\|null`                         |
| `schema.fields[].default`            | `DefaultValueContext\|null`                        |
| `schema.fields[].mutation`           | `fixed\|system\|null`                              |
| `schema.fields[].query`              | `FieldQueryContext\|null`                          |
| `schema.fields[].sensitive`          | `boolean`                                          |
| `schema.fields[].policy.read`        | `PolicyContext\|null`                              |
| `schema.fields[].policy.write`       | `PolicyContext\|null`                              |
| `schema.fields[].relation`           | `RelationContext\|null`                            |
| `schema.fields[].related`            | `RelatedContext\|null`                             |
| `schema.fields[].sources[]`          | `FieldSourceContext[]`                             |
| `schema.facets.storage`              | `SchemaStorageContext\|null`                       |
| `schema.facets.storage.namespace`    | `string\|null`                                     |
| `schema.facets.storage.renamed_from` | `string\|null`                                     |
| `schema.invariants[]`                | `SchemaInvariantContext[]`                         |
| `schema.invariants[].name`           | [`NameContext`](shared/name.md)                    |

## Property Paths

All property roots use the same family prefix:

```text
property.<kind>
properties.<plural_kind>[]
```

Each property kind documents its own fields:

| Kind      | Notable paths                                                                            | Contract                                                               |
| --------- | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Primitive | `property.primitive.kind`, `property.primitive.constraints`                              | [property.primitive.md](properties/primitive.md)                       |
| Enum      | `property.enum.values[]`, `property.enum.values[].name`, `property.enum.values[].value`  | [property.enum.md](properties/enum.md)                                 |
| Composite | `property.composite.fields[]`, `property.composite.fields[].value`                       | [property.composite.md](properties/composite.md)                       |
| Literal   | `property.literal.value`, `property.literal.value_json`                                  | [property.literal.md](properties/literal.md), [derived.md](derived.md) |
| Union     | `property.union.discriminant`, `property.union.members[]`                                | [property.union.md](properties/union.md)                               |
| Record    | `property.record.keys`, `property.record.values`                                         | [property.record.md](properties/record.md)                             |
| Tuple     | `property.tuple.items[]`                                                                 | [property.tuple.md](properties/tuple.md)                               |
| Generic   | `property.generic.parameters[]`, `property.generic.body`, `property.generic.arguments[]` | [property.generic.md](properties/generic.md)                           |
| Temporal  | `property.temporal.kind`, `property.temporal.point`, `property.temporal.constraints`     | [property.temporal.md](properties/temporal.md)                         |

## Operation Paths

| Path                                | Type                                               |
| ----------------------------------- | -------------------------------------------------- |
| `operation.name`                    | [`NameContext`](shared/name.md)                    |
| `operation.input`                   | `OperationInputContext\|null`                      |
| `operation.output`                  | `OperationOutputContext\|null`                     |
| `operation.failures[]`              | [`SemanticLinkContext[]`](shared/semantic-link.md) |
| `operation.emits[]`                 | [`SemanticLinkContext[]`](shared/semantic-link.md) |
| `operation.facets.http`             | `HttpFacetContext\|null`                           |
| `operation.access.policies[]`       | [`SemanticLinkContext[]`](shared/semantic-link.md) |
| `operation.execution.invalidates[]` | [`SemanticLinkContext[]`](shared/semantic-link.md) |

## Derived Paths

Derived context sits next to semantic context and is documented in [derived.md](derived.md).

| Path family                           | Meaning                                                                    |
| ------------------------------------- | -------------------------------------------------------------------------- |
| `*.is.*`                              | Classification booleans.                                                   |
| `*.has_*`                             | Presence booleans that are safe for falsey values such as `0` and `false`. |
| `*_json`                              | JSON literal strings safe for JSON-compatible generated code.              |
| `facets.http.path.segments[]`         | Normalized route path pieces.                                              |
| `schema.fields[].storage.primary_key` | Effective storage facts.                                                   |
| `<subject>.generated.*`               | Planning-aware generated representations.                                  |

## Absence and Demand

Context is demand-driven. A path exists in this catalogue only as a contract. Dryv still materializes only the roots and branches requested by template analysis.

When a requested value is absent:

| Shape                  | Value  |
| ---------------------- | ------ |
| optional scalar/object | `null` |
| collection             | `[]`   |

Templates should use the documented paths and should not parse Runtime IR pointers, map keys or generated filenames.
