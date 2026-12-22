# Schemas

This document describes the canonical Runtime IR contract. Authoring implementations may expose richer helpers, but they must lower into these resolved forms. Runtime IR does not preserve authoring selectors, shorthand, or compatibility shapes.

## Meaning

A Schema describes canonical structured software state.

Properties own reusable value meaning. Schemas compose those reusable values into structured state and add context-specific semantics such as usage, relationships, query capability, mutation rules, field-local sources, inheritance, projection, policies, and portable storage requirements.

Schema meaning is resolved and inspectable. Packs consume that meaning; they do not redefine it.

## Field order

`field_order` lists `projection.fields` and `fields` in authored order, so
forms keep a stable reading order. Every schema with a field has it, including one with a single field. Inherited fields come first, in the parent's order. A View does the
same for its parts in `part_order`. Renaming an entry never moves it.

## Copied fields

A plain schema that repeats a field with `Field.project` (TypeScript `.copiedFrom(User.field("name"))`)
records where it came from, so a form can be prefilled after a rename:

```yaml
fields:
  title:
    kind: property
    $ref: "#/properties/primitives/audit.Text"
    copied_from: { $ref: "#/schemas/audit.Project", field: name }
```

The copy keeps the source field's value. It is lineage only; a named projection records the same
link in `projection.fields.<name>.from`.

## Canonical field shape

Schema and composite fields use a flat shape. There is no `usage` wrapper.

```yaml
email:
  kind: property
  $ref: "#/properties/primitives/customers.Email"
  optional: true
  nullable: true
  array:
    min: 1
    max: 5
```

Absence has canonical meaning:

- no `optional` means required;
- no `nullable` means non-nullable;
- no `array` means scalar.

`array: {}` means an unbounded array. `array.min` and `array.max` constrain collection length.

Fields target one of:

- a Property;
- another Schema;
- intrinsic `unknown`;
- intrinsic `dynamic`.

Properties and Schemas remain the reusable semantic authority. Field usage does not mutate the referenced definition.

## Field defaults

A field may declare a literal canonical value or a named Expression reference as its default.

```yaml
status:
  kind: property
  $ref: "#/properties/enums/orders.Status"
  default: pending
```

Computed defaults use the canonical Expression registry rather than inline expression definitions.

## Mutation, find, sensitivity, and policies

Field mutation currently supports:

- `fixed`;
- `system`;
- `context`;
- `transition`.

Absence means normal mutable participation.

Query capability is explicit and resolved:

```yaml
email:
  kind: property
  $ref: "#/properties/primitives/customers.Email"
  find:
    filter: [contains, equal]
    sort: true
    search: true
```

Only capabilities compatible with the effective field target and usage are valid. Optional, nullable, and array usage enable their corresponding operators. `allow_nested: true` is only valid for Schema/composite targets.

Sensitivity is expressed as `sensitive: true`; absence means no local sensitivity declaration.

Field policies reference reusable Policies:

```yaml
policy:
  read:
    $ref: "#/policies/customers.CanReadEmail"
  write:
    $ref: "#/policies/customers.CanEditEmail"
```

Capabilities and policies remain distinct: capability says whether the behavior is semantically supported; policy says under which reusable rule it may be exercised.

## Effective Schema field references

Schema relationships reference effective Schema meaning, not physical serialized field locations.

Canonical field reference:

```yaml
$ref: "#/schemas/customers.Customer"
field: id
```

Do not use physical pointers such as:

```yaml
#/schemas/customers.Customer/fields/id
```

The effective reference remains valid when the field is inherited or projected because it identifies the Schema and effective field name rather than one storage location in the document.

## Inheritance

`extends` means specialization / IS-A.

```yaml
schemas:
  records.BaseRecord:
    abstract: true
    fields:
      id:
        kind: property
        $ref: "#/properties/primitives/shared.Id"

  customers.Customer:
    extends:
      $ref: "#/schemas/records.BaseRecord"
    fields:
      name:
        kind: property
        $ref: "#/properties/primitives/customers.Name"
```

Rules:

- one direct parent;
- deep inheritance is valid;
- inherited fields are implicit and must not be serialized again on a child;
- redefining an inherited field is invalid;
- inheritance cycles are invalid;
- effective Schema meaning includes the full ancestor chain.

`abstract: true` marks reusable non-final structured meaning. Absence means concrete.

## Relations

A forward relation is declared on a Property field and points to an effective field on another Schema.

```yaml
customerId:
  kind: property
  $ref: "#/properties/primitives/shared.Id"
  relation:
    target:
      $ref: "#/schemas/customers.Customer"
      field: id
    cardinality: many-to-one
    on_delete: restrict
```

Cardinality is one of:

- `one-to-one`;
- `one-to-many`;
- `many-to-one`;
- `many-to-many`.

Lifecycle behavior is one of:

- `restrict`;
- `cascade`;
- `detach`;
- `reset`.

Normal relation cycles and self-relations are valid. Cascade graphs are validated separately because delete/update cascade cycles can make lifecycle behavior unsafe or ambiguous.

Forward relation source and target fields must have compatible effective types.

## Reverse related fields

Reverse navigation is explicit and belongs on a Schema-valued field.

```yaml
orders:
  kind: schema
  $ref: "#/schemas/orders.Order"
  array: {}
  related:
    via:
      $ref: "#/schemas/orders.Order"
      field: customerId
    cardinality: one-to-many
```

`related.via` must resolve to a forward relation that targets the Schema represented by the reverse field. An optional `inverse` effective-field reference may make a paired relationship explicit.

`relation` and `related` are different semantic facts and cannot coexist on the same field.

## Field-local sources

Sources are Schema-field semantics. There is no root `sources` registry.

A field may own named sources for distinct purposes. The source selects its producing Operation output through a typed `OperationPortRef` rather than a separate Operation reference plus output name:

```yaml
countryId:
  kind: property
  $ref: "#/properties/primitives/shared.Id"
  sources:
    choices:
      purpose: options
      output:
        $ref: "#/operations/countries.ListCountries"
        direction: output
```

Purpose is one of:

- `value`;
- `resolve`;
- `options`.

Sources may bind Operation inputs either from the consuming field value or from another effective Schema field. Bindings are ordered objects with an explicit target Operation input port and typed source:

```yaml
inputs:
  - target:
      $ref: "#/operations/countries.ResolveCountry"
      direction: input
      field: code
    source:
      kind: field
      value:
        $ref: "#/schemas/customers.Customer"
        field: tenantId
  - target:
      $ref: "#/operations/countries.ResolveCountry"
      direction: input
      field: tenantId
    source:
      kind: value
```

`kind: value` means the consuming field value. `kind: field` references another effective Schema field.

Runtime validation checks that the output targets an existing Operation output port, each input binding targets an input port of that same Operation, duplicate targets are rejected, and bound input types are compatible. A field source is not a global data loader, transport endpoint, cache contract, query language, or UI widget definition.

## Storage facets

Portable storage requirements belong to Schema under `facets.storage`. There is no root `storage` registry and no Storage reference from Feature.

`namespace` is the logical storage namespace, such as a database schema. When a schema doesn't set one, it comes from the nearest group up the owning group chain that sets `facets.storage.namespace`. Physical details (column names, database types, transformers) are pack decisions, never IR.

### Renames

A stored name can change without losing data. `facets.storage.renamed_from` is the table name the storage had before, and `renamed_from` on a field is the name the field had before:

```yaml
fields:
  headline:
    {
      kind: property,
      $ref: "#/properties/primitives/Name",
      renamed_from: title,
    }
facets:
  storage:
    name: writers
    renamed_from: authors
```

A field cannot be renamed from a field the schema still declares, or from the same field as another one, and `renamed_from` must differ from the storage `name`. Whether and how data moves is up to the pack; packs that do not upgrade databases ignore these hints.

Concrete stored Schema:

```yaml
facets:
  storage:
    name: customers
    kind: persistent
    primary_key: [id]
    indexes:
      - fields: [email]
        unique: true
        where: { $ref: "#/expressions/customers.EmailVerified" }
      - fields: [tenantId, externalId]
        unique: true
      - fields: [createdAt]
        name: customer_created_at
    constraints:
      - name: NoOverlappingTerms
        kind: no-overlap
        scope: [customerId]
        start: validFrom
        end: validUntil
```

Constraint kinds: `no-overlap` (`scope`, `start`, `end`, optional `where`: a boolean expression over `value` limiting the rows it applies to), `acyclic` (`field`: a self-reference that never returns to its row), `same-as` (`field`, `match`: where the self-reference is set, the referenced row has equal `match` values; PostgreSQL lowers it to a composite foreign key) and `references` (`fields`, `target`, `target_fields`: a composite foreign key to another schema, for relations that must also agree on an owner; rows where any of `fields` is null are not checked, and PostgreSQL adds the unique key the target needs).

Indexes can select an access `method` from `btree`, `gist`, `gin`, `brin`, and `hash`. The default is `btree`. The method is part of the index signature. TypeScript authors can write `storage("features").index("geometry").using("gist")`. Python authors can set `method` in an `indexes` entry or follow the entry with `.using("gist")`.

Use `.unique("featureId", "geometryRoleId").where(rules.Current)` for one current revision per feature and role, with `Current` defined as a null check on the end-of-validity field. The PostgreSQL migration adapter supports a single field's `IS NULL` or `IS NOT NULL` predicate and compares the normalized predicate to the catalog. A unique partial index allows multiple historical rows and enforces uniqueness only for rows covered by its predicate. Use a separate validity rule to prohibit overlapping historical windows.

A geometry field uses `kind: geometry` with a `geometry` specification. Its `shape` can be
`any`, `point`, `linestring`, `polygon`, `multipoint`, `multilinestring`, `multipolygon` or
`geometrycollection`. Specify the PostGIS SRID and optionally `dimensions: xyz`, `xym` or
`xyzm`. The default is `xy`. TypeScript authors can write
`field(geometry({ shape: "point", srid: 4326 }))`.

A stored column has `generated: { expression, stored: true }`, where `expression` references
a registered expression. TypeScript authors attach it with `field(...).generated(expressionRef)`.
Register a calculation with `expression.spatial.envelope("geometry")`,
`expression.spatial.centroid("geometry")` or `expression.spatial.area("geometry")`.
Python exposes `expression.spatial("centroid", "geometry")`. PostgreSQL computes these columns
when writing the base geometry. The envelope uses shape `any` because a degenerate envelope
can be a point or line. A centroid can use shape `point`. Both use the source SRID in XY.
Area uses a double and reports square coordinate-system units. Generated fields cannot appear in
create or edit projections.

`schema.views` maps database view names to a registered read `query` rooted in that schema.
For example, `geometries.views({ current_geometries: { query: current } })` uses the
schema's storage namespace. Set `namespace` to override it or `materialized: true` to
use a materialized view. The supported query selects direct columns and can filter with one
direct null check. Parameters, ordering, pagination and relation traversal require a separate
extension of the view contract.

A canonical store can declare `extensions: [postgis]`. PostgreSQL migration plans also infer
PostGIS from geometry columns. They install missing requirements before table DDL and retain
installed extensions after a requirement is removed.

An index may also declare `operator_class` (applied to every column) or `text_search` (a full-text configuration; needs method `gin` or `gist`, one field and no `unique`). A geometry field may set `geography: true`. The PostgreSQL migration planner reports an index with either option, and a geography column, as needing a reviewed mapping instead of dropping them; packs read the options from the context.

`lookups` say how records of the schema are looked up: `by` lists the fields a read filters by and `order` the fields it returns them in. A lookup is intent only; a pack chooses the index, sort key or partition that serves it. The fields must resolve on the effective schema, and a lookup is unique by its `by` and `order`. Once a schema declares lookups, a read of it that filters by no field that leads a key, an index or a lookup gets the warning `ir.query.no_lookup`. A schema with no lookups is not checked. Python authors write `Storage("drafts").lookup(by=(cls.organization_id, cls.status), order=cls.created_at)`.

`constraints` are named storage rules that are neither column checks nor indexes. `no-overlap` means rows with equal `scope` values (null equals null) must not have overlapping half-open windows `[start, end)`; a null `end` is an open window. `scope`, `start` and `end` must resolve to effective fields. Packs lower it (PostgreSQL: an exclusion constraint) or report it unsupported. Constraints are projected to generators with inherited ones first, like indexes.

`kind` defaults to `persistent`; `volatile` is also allowed.

Indexes have one canonical object shape:

```yaml
fields: [fieldA, fieldB]
unique: true # optional; absence means false
name: index_name # optional
where: { $ref: "#/expressions/customers.EmailVerified" } # optional boolean predicate
```

There is no scalar index shorthand and no separate uniqueness list.
The predicate must resolve to boolean and may read only the owning Schema's effective fields
through the `value` context. Persistence packs decide whether they can enforce its expression form.

Storage fields resolve against effective Schema fields, including inherited fields.

### Storage inheritance

Abstract Schemas may contribute storage rules without concrete identity:

```yaml
records.StoredRecord:
  abstract: true
  fields:
    id:
      kind: property
      $ref: "#/properties/primitives/shared.Id"
  facets:
    storage:
      primary_key: [id]
```

A concrete descendant that inherits or declares storage rules must complete the facet with its own local `name`:

```yaml
customers.Customer:
  extends:
    $ref: "#/schemas/records.StoredRecord"
  facets:
    storage:
      name: customers
```

Rules:

- abstract storage facets must not declare a concrete storage name;
- concrete storage names do not inherit;
- inherited primary keys remain implicit and cannot be redefined;
- local indexes may extend inherited indexes;
- inherited index name/signature conflicts fail;
- concrete stored Schemas are inheritance terminals and cannot have descendants.

A field may declare `deferred_relation: { target: "<schema registry name>.<field>", reason }` for a relation to a target that is not authored yet. It carries no foreign key and cannot also declare `relation`. Validation fails with `ir.relation.deferred_target_exists` once the target schema and field exist in the composed IR, so a deferral is replaced by a real relation instead of forgotten.

Provider/database-specific details such as ORM decorators, repository classes, SQL dialects, partitioning, provider options, and generated table code remain pack/usage concerns.

## Projection

Projection derives a new structured shape from exactly one original non-projected Schema while preserving explicit lineage.

Canonical Runtime IR is fully resolved:

```yaml
projection:
  source:
    $ref: "#/schemas/customers.Customer"
  purpose: read
  policies:
    - $ref: "#/policies/customers.CanReadCustomer"
  fields:
    displayName:
      from: name
    email:
      from: email
      optional: true
    slug:
      from: slug
```

Projection purposes are:

- `read`;
- `create`;
- `edit`;
- `find`;
- `custom`.

The Runtime IR does not preserve authoring selectors such as pick/omit/capability selectors or wildcard heuristics. Authoring may offer such helpers, but the compiler must lower them into the explicit `fields` map above.

The TypeScript and Python Authors require an explicit purpose helper. An unqualified `projection(source)` is invalid, and `custom` additionally requires an explicit non-empty `pick`. Purpose helpers derive the eligible field set, while `pick`, `omit`, `rename` and usage amendments refine it. Both compilers sort and lower the result to the same explicit canonical map; the Engine never derives hidden fields.

Each projected output field records its source field through `from`. Projection may rename and alter usage only; it cannot redefine the underlying Property/Schema target.

Usage amendments are explicit. Omitted usage members inherit the source usage. Explicit `optional`/`nullable` booleans can tighten or loosen those dimensions; `array: false` makes the projected field scalar, while an array object sets projected array usage.

A projected Schema may add independent local fields through its normal `fields` map. Local fields and projected output fields must not collide.

### Projection safety

Projection rules:

- source must resolve to an original non-projected Schema;
- projection-from-projection is invalid;
- projection inheritance is invalid;
- abstract projections are invalid;
- projection storage facets are invalid;
- projection must contain at least one explicit field mapping;
- source field names must resolve against effective source fields;
- required field policies must be present in `projection.policies`.

Purpose-specific restrictions are validated:

- `read`: readable normal/system/related fields may be projected, subject to read policies;
- `create`: system-, context- and transition-managed and reverse-related fields are excluded, and write policies apply;
- `edit`: has create restrictions and also excludes fixed fields;
- `find`: projected source fields must expose find capability and required read policies;
- `custom`: explicit mappings remain structurally and referentially validated without inventing an implicit purpose.

## Query-derived result schemas

A schema can declare `from_query` with a reference to a named query and an
optional `selection_path` of nested selection aliases. The Engine resolves
fields from the query selection, including types, nullable to-one shapes,
to-many arrays and counts. Each nested selection needs a registered derived
schema for its path. A query-derived schema has no local fields, inheritance,
projection or storage facet. A response envelope can reference it as a nested
field or array.

## Effective Schema resolution

Consumers should reason about effective meaning, not raw declaration location.

Effective fields are resolved from:

1. inherited ancestor fields;
2. explicit projection mappings when the Schema is a projection;
3. local fields.

Invalid collisions/redefinitions are rejected rather than resolved by hidden precedence.

Effective-field references, relations, related fields, storage rules, examples, validation, and inspection all operate on this same resolved meaning.

Inspection preserves provenance separately: projection lineage shows each projected output field and its source effective field; inheritance remains visible through `extends`; storage dependencies point to effective Schema fields.

## Invariants

An invariant is a named rule that every valid value of the schema satisfies. The rule is a boolean expression declared in `expressions`. It reads the schema's fields through the `value` context, exactly as composite invariants do.

```yaml
expressions:
  commerce.QuantityPositive:
    group: { $ref: "#/groups/commerce" }
    value:
      operator: greater-than
      left: { context: value, path: [quantity] }
      right: { value: 0 }

schemas:
  commerce.CartItem:
    invariants:
      - name: quantityPositive
        rule: { $ref: "#/expressions/commerce.QuantityPositive" }
        message: Quantity must be at least 1
```

- `name` is alphanumeric, starts with a letter, and is unique within the schema. `message` is optional plain text.
- A rule may read only the `value` context, and every path must resolve to one of the schema's effective fields. Diagnostics: `ir.schema.invariant_unknown_context`, `ir.schema.invariant_unresolved_field`, `ir.schema.invariant_type_mismatch`.
- Invariants are for rules across fields or computed rules. Single-field limits (range, length, pattern) stay field constraints.
- **Effective invariants.** `extends` inherits every parent invariant. A projection carries over a source invariant only when every field the rule reads is projected under the same name; otherwise it's dropped. A local invariant with the same name replaces an inherited one.

### Expression nodes

An expression is one tree of nodes, shared by invariants, read rules, policies and checks. Beside comparisons (`equal`, `not-equal`, `less-than`, `less-than-or-equal`, `greater-than`, `greater-than-or-equal`), arithmetic, `and`, `or`, `not` and the temporal functions, four function nodes test a value:

| Node                                     | Result                                                                                                                                                       |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `{ function: contains, value, operand }` | The text `value` contains the text `operand`. `starts-with` and `ends-with` match its start and end. Matching is case-sensitive and both sides must be text. |
| `{ function: is-null, value }`           | The value is null.                                                                                                                                           |
| `{ function: is-empty, value }`          | A text is empty or a collection has no member.                                                                                                               |
| `{ function: exists, value }`            | The related record or collection member that `value` names is present.                                                                                       |

```yaml
expressions:
  accounts.Unclosed:
    group: { $ref: "#/groups/accounts" }
    unknown: "false"
    value:
      operator: and
      values:
        - { function: is-null, value: { context: value, path: [closed_at] } }
        - {
            function: starts-with,
            value: { context: value, path: [name] },
            operand: { value: "tmp-" },
          }
```

**Null and unknown.** Null is a value, not an error. `is-null` is always true or false. `equal` and `not-equal` compare null as a value: null equals null and nothing else. An ordering comparison (`less-than` and the rest), a text match or `is-empty` with a null operand is _unknown_. Logic is three-valued: `and` is false when any operand is false and unknown when none is false but one is unknown; `or` is true when any operand is true and unknown when none is true but one is unknown; `not` of unknown is unknown.

| a       | b       | a `and` b | a `or` b | `not` a |
| ------- | ------- | --------- | -------- | ------- |
| true    | unknown | unknown   | true     | false   |
| false   | unknown | false     | unknown  | true    |
| unknown | unknown | unknown   | unknown  | unknown |

Where a condition decides something (a read filter, a rule, a policy, an index predicate), unknown means the expression's `unknown` outcome: `"false"` when omitted, so a record with a null is not matched, or `"true"`. Operand types are checked: a text match on a number is `ir.expression.operand_type_mismatch`.

## Metadata

Schemas and fields may use universal semantic metadata such as `tags` and structured `notes`. Metadata does not create hidden behavior.

## Boundaries

Schemas do not own:

- reusable Property value/type meaning;
- reusable Policy definitions;
- Operation execution/retry/transport behavior;
- Workflow orchestration;
- Event occurrence definitions;
- Part/View/Presentation experience behavior;
- framework ORM models;
- database-provider implementation details;
- generated file/folder structure.

Schemas may reference Properties, Policies, Operations, and other Schemas when structured-state meaning requires those relationships.

## Canonical summary

The established Schema surface includes:

- structured state definitions;
- flat fields and contextual usage;
- literal/expression defaults;
- mutation, find, sensitivity, and field policy semantics;
- deep single-parent inheritance with implicit inherited fields;
- effective Schema-field references;
- forward relations and reverse related fields;
- field-local named sources;
- Schema-owned `facets.storage`;
- explicit resolved projections with purpose and lineage;
- Schema examples;
- universal semantic metadata.

There are no canonical root Source or Storage registries, no field `usage` wrapper, no physical Schema-field reference convention, and no weak projection selector representation in Runtime IR.

## Examples and invariants

A schema example must satisfy the schema's invariants (`ir.example.invariant_violated`). A property with no authored example gets a [synthesised](example-synthesis.md) value, so most schemas have a derived `schema.example`. Packs that need a valid payload read `schema.example` from the context: the first authored example that holds, else one derived from property examples (an ordered pair is swapped into order, nullable keys are left out), or null when none can be made safely.

## Record ownership

`owner` names the field saying who a record belongs to and the policy value that must match it.
Authoring adds the policy, the scope and the create assignment to each query and mutation on the
schema, and on schemas extending it. An operation that works across owners lists the schema in
`across` and requires a policy with the `authorization` role.

```python
return SchemaFacets(storage=..., owner=Owner(cls.organization, Member.field(Actor.organization)))
```

### Ownership through a relation

An owner that names only a field, `{field: project}`, follows that required to-one foreign key to an
owned schema; the chain ends at a policy value. Operations are scoped with `through`, the relations
to follow, and templates receive `related` instead of `target`. A create binds the same scope to the
parent it names and declares the failure for a parent that is not there.

Queries may follow the ownership relation in either direction, so related counts stay with the same
owner. Reaching an owned schema by any other relation, or writing a link to one, is rejected unless
the operation lists it in `across`.

```python
return SchemaFacets(storage=..., owner=Owner(cls.project))
```

### One of two owners

A record belongs to exactly one of two owners. Both owner fields are nullable and each has its own
policy value; scope bindings are marked `any_of`, so a record matches the one that is set. Authoring
requires `either` of the two policies. A create requires the policy it fills from and assigns that
one owner; no update can change either field.

```python
return SchemaFacets(
    storage=...,
    owner=(
        Owner(cls.account, Account.field(Actor.account)),
        Owner(cls.organization, Member.field(Actor.organization)),
    ),
)
```
