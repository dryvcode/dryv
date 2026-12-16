# view

## Intent

A semantic user-facing view composed from named context values, independently meaningful parts, and one or more surface presentations.

Exact selection subject:

```yaml
subject: view
```

Canonical Runtime IR is the semantic authority. This page documents its renderer-facing projection.

## Scope envelope

| Scope                 | Context                              |
| --------------------- | ------------------------------------ |
| `each`                | `view: ViewContext`                  |
| `all`                 | `views: ViewContext[]`               |
| collection candidates | `collects.group`, `collects.feature` |

For `collects.<dimension>`, the singular collector is added beside the plural selected-subject array. A collector is valid only when ownership is semantically provable.

## Context tree

| Context path                   | Type                        | Meaning / template use                                               |
| ------------------------------ | --------------------------- | -------------------------------------------------------------------- |
| `view.id`                      | `string`                    | Opaque stable semantic identity.                                     |
| `view.name`                    | `NameContext`               | Stable semantic identity and finite naming variants.                 |
| `view.description`             | `string\|null`              | Human semantic description.                                          |
| `view.tags`                    | `string[]`                  | Semantic classifiers; empty when none.                               |
| `view.roles`                   | `string[]`                  | Descriptive role words from this concept's own set; empty when none. |
| `view.notes`                   | `NoteContext[]`             | Advisory usage/security/implementation notes.                        |
| `view.group`                   | `SemanticLinkContext\|null` | Owning semantic group.                                               |
| `view.feature`                 | `SemanticLinkContext\|null` | Canonical owning feature, when present.                              |
| `view.context`                 | `NamedValueContext[]`       | Named semantic values available to the view.                         |
| `view.parts`                   | `ViewPartContext[]`         | Same item contract as the `view.part` subject.                       |
| `view.presentations`           | `ViewPresentationContext[]` | Named surface presentations.                                         |
| `view.presentations[].name`    | `NameContext`               | Presentation identity.                                               |
| `view.presentations[].surface` | `SemanticLinkContext`       | Target surface.                                                      |

## Usage rules

- `view.parts[]` must reuse the exact `ViewPartContext`.
- Making parts selectable does not flatten them out of the view hierarchy.
- Context/presentation map keys become explicit names.

## Template example — Handlebars / React composition

```hbs
export function {{file.symbol}}() {
  return (
    <main>
    {{#each view.parts}}
      <{{name.pascal}} />
    {{/each}}
    </main>
  );
}
```

The example uses semantic context only. Any `renderType`/`render_type` helper shown is a pack-owned macro/partial consuming the documented `TypeContext`, not hidden Dryv context.
