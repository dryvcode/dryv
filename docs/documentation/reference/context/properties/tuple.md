# property.tuple

## Intent

A reusable ordered heterogeneous tuple.

Exact selection subject:

```yaml
subject: property.tuple
```

Canonical Runtime IR is the semantic authority. This page documents its renderer-facing projection.

## Scope envelope

| Scope                 | Context                                     |
| --------------------- | ------------------------------------------- |
| `each`                | `property.tuple: TuplePropertyContext`      |
| `all`                 | `properties.tuples: TuplePropertyContext[]` |
| collection candidates | `collects.group`, `collects.feature`        |

For `collects.<dimension>`, the singular collector is added beside the plural selected-subject array. A collector is valid only when ownership is semantically provable.

## Context tree

| Context path                   | Type                        | Meaning / template use                                               |
| ------------------------------ | --------------------------- | -------------------------------------------------------------------- |
| `property.tuple.id`            | `string`                    | Opaque stable semantic identity.                                     |
| `property.tuple.name`          | `NameContext`               | Stable semantic identity and finite naming variants.                 |
| `property.tuple.description`   | `string\|null`              | Human semantic description.                                          |
| `property.tuple.tags`          | `string[]`                  | Semantic classifiers; empty when none.                               |
| `property.tuple.roles`         | `string[]`                  | Descriptive role words from this concept's own set; empty when none. |
| `property.tuple.notes`         | `NoteContext[]`             | Advisory usage/security/implementation notes.                        |
| `property.tuple.group`         | `SemanticLinkContext\|null` | Owning semantic group.                                               |
| `property.tuple.feature`       | `SemanticLinkContext\|null` | Canonical owning feature, when present.                              |
| `property.tuple.lifecycle`     | `LifecycleContext`          | Deprecation/removal semantics.                                       |
| `property.tuple.items`         | `TupleItemContext[]`        | Ordered elements.                                                    |
| `property.tuple.items[].index` | `integer`                   | Canonical position.                                                  |
| `property.tuple.items[].type`  | `TypeContext`               | Element type.                                                        |

## Usage rules

- Tuple item order is semantic and must be preserved exactly.

## Template example — Jinja / TypeScript tuple

```jinja
export type {{ file.symbol }} = [
{% for item in property.tuple.items %}
  {{ render_type(item.type) }}{{ "," if not loop.last else "" }}
{% endfor %}
];
```

The example uses semantic context only. Any `renderType`/`render_type` helper shown is a pack-owned macro/partial consuming the documented `TypeContext`, not hidden Dryv context.
