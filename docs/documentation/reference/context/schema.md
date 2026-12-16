# schema

Derived additions: `has_*` presence facts, `*_json` literals, `fields[].storage.primary_key` and field-link `generated`. See [derived.md](derived.md).

## Intent

A named structured semantic object used for entities, DTOs, requests/responses, persistence models, and reusable domain structures.

Exact selection subject:

```yaml
subject: schema
```

Canonical Runtime IR is the semantic authority. This page documents its renderer-facing projection.

## Scope envelope

| Scope                 | Context                              |
| --------------------- | ------------------------------------ |
| `each`                | `schema: SchemaContext`              |
| `all`                 | `schemas: SchemaContext[]`           |
| collection candidates | `collects.group`, `collects.feature` |

For `collects.<dimension>`, the singular collector is added beside the plural selected-subject array. A collector is valid only when ownership is semantically provable.

## Context tree

This file defines only schema-local context. Shared/nested contexts are referenced, not duplicated.

| Context path                                      | Type                                                                                   | Meaning / template use                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ------------------------------------------------- | -------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `schema.id`                                       | `string`                                                                               | Opaque stable semantic identity.                                                                                                                                                                                                                                                                                                                                                                                                       |
| `schema.name`                                     | `NameContext`                                                                          | See shared `NameContext` in [README.md](README.md).                                                                                                                                                                                                                                                                                                                                                                                    |
| `schema.description`                              | `string\|null`                                                                         | Human semantic description.                                                                                                                                                                                                                                                                                                                                                                                                            |
| `schema.tags`                                     | `string[]`                                                                             | Semantic classifiers.                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `schema.roles`                                    | `string[]`                                                                             | Descriptive role words from this concept's own set; empty when none.                                                                                                                                                                                                                                                                                                                                                                   |
| `schema.notes`                                    | `NoteContext[]`                                                                        | See [README.md](README.md).                                                                                                                                                                                                                                                                                                                                                                                                            |
| `schema.group`                                    | `SemanticLinkContext\|null`                                                            | Owning group link; see [README.md](README.md).                                                                                                                                                                                                                                                                                                                                                                                         |
| `schema.feature`                                  | `SemanticLinkContext\|null`                                                            | Canonical owning feature, when present.                                                                                                                                                                                                                                                                                                                                                                                                |
| `schema.role`                                     | `SchemaRole\|null`                                                                     | One of `entity`, `value`, `request`, `response`, `command`, `query`, `filter`, `event`, `view-model`, `config`.                                                                                                                                                                                                                                                                                                                        |
| `schema.abstract`                                 | `boolean`                                                                              | Whether the schema contributes meaning without direct concrete identity.                                                                                                                                                                                                                                                                                                                                                               |
| `schema.extends`                                  | `SchemaContext\|null`                                                                  | Full context of the base schema from this file, demand-resolved.                                                                                                                                                                                                                                                                                                                                                                       |
| `schema.source`                                   | `SchemaSourceContext\|null`                                                            | The projection this schema derives from: `schema` link, `purpose` (`read\|create\|edit\|query\|custom`), `fields[]` as `{name, source}`, and `policies`. `null` for original schemas.                                                                                                                                                                                                                                                  |
| `schema.fields`                                   | `SchemaFieldContext[]`                                                                 | Effective fields ordered by name: local fields, projected fields (with their optional/nullable/array overrides) and fields inherited through `extends`.                                                                                                                                                                                                                                                                                |
| `schema.facets.storage`                           | `SchemaStorageContext\|null`                                                           | Storage semantics unique to schema.                                                                                                                                                                                                                                                                                                                                                                                                    |
| `schema.facets.storage.namespace`                 | `string\|null`                                                                         | Effective storage namespace: the schema's own, else the nearest group default.                                                                                                                                                                                                                                                                                                                                                         |
| `schema.facets.storage.renamed_from`              | `string\|null`                                                                         | The table name this storage had before.                                                                                                                                                                                                                                                                                                                                                                                                |
| `schema.facets.storage.indexes[]`                 | `SchemaStorageIndexContext`                                                            | Index field names, uniqueness, predicate presence and bounded predicate form.                                                                                                                                                                                                                                                                                                                                                          |
| `schema.facets.storage.constraints[]`             | `SchemaStorageConstraintContext[]`                                                     | Effective storage constraints (inherited first). `kind` is `no-overlap`: rows with equal `scope` values (null equals null) must not have overlapping half-open windows `[start, end)`; a null `end` is open. Fields: `name` (NameContext), `kind`, `scope[]`, `start`, `end`, `field`, `match[]` (NameContexts), and for `references`: `fields[]`, `target` (semantic link; use `target.id` to find the schema) and `target_fields[]`. |
| `schema.facets.storage.indexes[].method`          | `string`                                                                               | Index access method, including the default `btree`.                                                                                                                                                                                                                                                                                                                                                                                    |
| `schema.facets.storage.indexes[].operator_class`  | `string\|null`                                                                         | Operator class applied to every column of the index (for example a pattern class), or null.                                                                                                                                                                                                                                                                                                                                            |
| `schema.facets.storage.indexes[].text_search`     | `string\|null`                                                                         | Full-text configuration of a one-field gin or gist index, or null.                                                                                                                                                                                                                                                                                                                                                                     |
| `schema.facets.storage.constraints[].where`       | `SchemaStoragePredicateContext\|null`                                                  | `no-overlap` only: the rows the rule applies to (same shape as an index `where`); null otherwise.                                                                                                                                                                                                                                                                                                                                      |
| `schema.facets.storage.indexes[].where`           | `SchemaStoragePredicateContext\|null`                                                  | Full expression and bounded form; null when the index has no predicate.                                                                                                                                                                                                                                                                                                                                                                |
| `schema.facets.storage.indexes[].where.rule`      | `ExpressionContext`                                                                    | Complete predicate expression tree, demand-resolved for pack renderers.                                                                                                                                                                                                                                                                                                                                                                |
| `schema.facets.storage.indexes[].where.form`      | `InvariantFormContext`                                                                 | Bounded comparison form; `opaque` means the predicate has no supported simple form.                                                                                                                                                                                                                                                                                                                                                    |
| `…where.form.comparisons[]`                       | `InvariantComparisonContext[]`                                                         | Predicate comparisons over effective fields and literals.                                                                                                                                                                                                                                                                                                                                                                              |
| `schema.invariants`                               | `SchemaInvariantContext[]`                                                             | Effective invariants: inherited, carried over from a projection source, then local.                                                                                                                                                                                                                                                                                                                                                    |
| `schema.invariants[].name`                        | `NameContext`                                                                          | Stable invariant name, for constraint names such as `chk_cart_item_quantity_positive`.                                                                                                                                                                                                                                                                                                                                                 |
| `schema.invariants[].message`                     | `string\|null`                                                                         | Optional error message.                                                                                                                                                                                                                                                                                                                                                                                                                |
| `schema.invariants[].rule`                        | `ExpressionContext`                                                                    | The rule's full expression, demand-resolved.                                                                                                                                                                                                                                                                                                                                                                                           |
| `schema.invariants[].form.kind`                   | `comparison\|all\|any\|any-of-all\|all-of-any\|opaque`                                 | The rule's simplest fixed-depth shape, computed by the Engine. `opaque` means the rule has no simple form.                                                                                                                                                                                                                                                                                                                             |
| `schema.invariants[].form.comparisons[]`          | `InvariantComparisonContext[]`                                                         | One entry for `comparison`, several for `all`/`any`, none for `opaque`.                                                                                                                                                                                                                                                                                                                                                                |
| `schema.invariants[].form.groups[].comparisons[]` | `InvariantComparisonContext[]`                                                         | For `any-of-all` (one group holds, each group needing all its comparisons: exactly one key set) and `all-of-any` (every group needs one of its comparisons: at most one key set); a bare comparison is a group of one. Rules nested deeper than two levels stay `opaque`.                                                                                                                                                              |
| `…comparisons[].operator`                         | `equal\|not-equal\|less-than\|less-than-or-equal\|greater-than\|greater-than-or-equal` | Comparison operator.                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `…comparisons[].left` / `.right`                  | `InvariantOperandContext`                                                              | `kind` is `field`, `literal` or `arithmetic`. `field` is a `NameContext` for a top-level field; `value` is the literal; `operator` and `terms[]` describe arithmetic over fields and literals.                                                                                                                                                                                                                                         |
| `schema.examples`                                 | `CanonicalValue[]`                                                                     | Whole-schema examples.                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `schema.example`                                  | `CanonicalValue\|null`                                                                 | One valid example: the first authored example that satisfies the invariants, else one built from each property's authored example, an enum's first value, or a value [synthesised](../ir/example-synthesis.md) from its format and constraints, with ordered pairs put in order; null when none can be made.                                                                                                                           |
| `schema.example_sources[]`                        | list                                                                                   | Where each part of `schema.example` came from, in field order. Empty when `example` is null.                                                                                                                                                                                                                                                                                                                                           |
| `schema.example_sources[].field`                  | `string\|null`                                                                         | The field, or null when a whole authored schema example was used.                                                                                                                                                                                                                                                                                                                                                                      |
| `schema.example_sources[].origin`                 | `"authored-schema"\|"authored-property"\|"enum-value"\|"synthesised"`                  | Authored, an enum's first value, or synthesised by the Engine.                                                                                                                                                                                                                                                                                                                                                                         |
| `schema.example_sources[].rule`                   | `string\|null`                                                                         | For `synthesised`: the rule that made the value, such as `format:uuid`, `pattern:match`, `length`, `number:integer` or `temporal:instant`.                                                                                                                                                                                                                                                                                             |

Database views are available at `schema.views[]`. Each item has `name`, `namespace`,
`materialized`, `columns[]` with a source `field` and output `name`, and optional `where`
with `field` and `is_null`. The source table is the schema that owns the view.

### SchemaFieldContext

| Context path                   | Type                        | Meaning / template use                                                                |
| ------------------------------ | --------------------------- | ------------------------------------------------------------------------------------- |
| `schema.fields[].name`         | `NameContext`               | Field identity; shared context from [README.md](README.md).                           |
| `schema.fields[].renamed_from` | `NameContext\|null`         | The name this field had before.                                                       |
| `schema.fields[].value`        | `SemanticValueContext`      | Exact field-value contract from [shared/semantic-value.md](shared/semantic-value.md). |
| `schema.fields[].tags`         | `string[]`                  | Tags on the effective field, or an empty list.                                        |
| `schema.fields[].roles`        | `string[]`                  | Descriptive role words from this concept's own set; empty when none.                  |
| `schema.fields[].notes`        | `NoteContext[]`             | [Advisory metadata](shared/explanation.md) on the effective field, or an empty list.  |
| `schema.fields[].optional`     | `boolean`                   | Field-local optional presence.                                                        |
| `schema.fields[].nullable`     | `boolean`                   | Field-local nullable value.                                                           |
| `schema.fields[].array`        | `ArrayBoundsContext\|null`  | Field-local array cardinality.                                                        |
| `schema.fields[].default`      | `DefaultValueContext\|null` | Canonical value or expression default.                                                |
| `schema.fields[].mutation`     | `fixed\|system\|null`       | Mutation rule.                                                                        |
| `schema.fields[].find`         | `FieldFindContext\|null`    | Filter/sort/search/nesting capabilities.                                              |
| `schema.fields[].sensitive`    | `boolean`                   | Sensitive-data marker.                                                                |
| `schema.fields[].policy.read`  | `PolicyContext\|null`       | Full policy context from [policy.md](policy.md), demand-resolved.                     |
| `schema.fields[].policy.write` | `PolicyContext\|null`       | Full policy context from [policy.md](policy.md), demand-resolved.                     |
| `schema.fields[].relation`     | `RelationContext\|null`     | Field-local relation semantics.                                                       |
| `schema.fields[].related`      | `RelatedContext\|null`      | Derived/inverse relation semantics.                                                   |
| `schema.fields[].sources`      | `FieldSourceContext[]`      | Field-local value/resolve/options source bindings.                                    |

`schema.fields[].value.is.geometry` identifies a geometry value.
Its `value.geometry` branch exposes `shape`, `srid`, effective `dimensions` and `geography` (true when the column is stored as a geography).
A generated column exposes `schema.fields[].generated` with its `function`, source `field`
and `stored` setting. Project-specific scheme tags are available through `field.tags`.

Inherited and projected fields retain the source field's tags and notes, including when a projection renames the field. Packs can request `schema.fields[].tags` to read conventions such as `scheme:geo.feature.type`.

A reusable property's constraints are therefore reached naturally through the field value, for example:

```text
schema.fields[].value.property.primitive.constraints.length
schema.fields[].value.property.primitive.constraints.range
schema.fields[].value.property.primitive.constraints.precision
schema.fields[].value.property.primitive.constraints.scale

schema.fields[].value.property.enum.values

schema.fields[].value.property.temporal.constraints

schema.fields[].value.property.composite.fields
```

Those subtrees are not redefined here; they are the full matching property contexts from their subject files.

## Usage rules

- `fields` is the effective generation view; templates should not rebuild inheritance/derivation semantics.
- `role` says what the schema does; `source` says where its shape came from.
- Storage stays under `facets.storage`.

## Template example — Handlebars / TypeScript DTO

```hbs
{{#each file.dependencies}}
{{#if symbol}}
import { {{symbol}} } from "{{path.relative}}";
{{/if}}
{{/each}}

export interface {{file.symbol}} {
{{#each schema.fields}}
  {{name.camel}}{{#if optional}}?{{/if}}:
  {{renderFieldValue value ../file.dependencies}}{{#if nullable}} | null{{/if}};
{{/each}}
}
```

The example uses semantic context for field meaning and `file` metadata for exact generated representation identity. `renderFieldValue` is a pack-owned macro that resolves generated schema/property types through `file.dependencies` instead of guessing their symbols from semantic casing. Any `renderType`/`render_type` helper shown is a pack-owned macro/partial consuming the documented `TypeContext`, not hidden Dryv context.

## Facet cardinality

Initial storage cardinality is singular:

```text
schema.facets.storage  0..1
```

One schema has at most one canonical storage mapping in the initial contract. Multiple target-specific physical representations belong to pack generation, not multiple semantic storage facets.
