# Properties

Properties are reusable value definitions shared across Dryv Authoring, canonical Runtime IR, and template packs.

This page describes the current contract. Earlier unpublished Property shapes are not compatibility inputs.

## Reusable property families

Canonical Runtime IR has exactly nine property registries:

```text
primitives
enums
composites
literals
unions
records
tuples
generics
temporal
```

There is no catch-all `types` registry and there are no `unknowns` or `dynamics` registries.

## Primitive properties

Primitive properties are string, number, and boolean definitions.

String semantics are explicit:

```yaml
properties:
  primitives:
    DisplayName:
      type: string
      kind: text
      length:
        min: 1
        max: 120

    Email:
      type: string
      kind: format
      format: email
```

Number semantics use `type: number` with a numeric `kind`:

```yaml
properties:
  primitives:
    Count:
      type: number
      kind: integer
      format: non-negative-integer
      range:
        min: 0

    Price:
      type: number
      kind: decimal
      format: money
      precision: 12
      scale: 2
      currency: KES

    PriceCents:
      type: number
      kind: integer
      format: money
      minor_units: true
      currency: KES
```

`integer` is not a primitive `type`.

Money is a number with `format: money`. In major units it's a `decimal` with precision and scale. With `minor_units: true` it's an `integer` count of minor units (cents). `currency` is an optional ISO 4217 code. `currency` and `minor_units` are valid only on money.

## Text normalization

Text properties may explicitly declare normalization in the existing `v1alpha1` contract:

```yaml
properties:
  primitives:
    shared.Name.allowEmpty:
      group: { $ref: "#/groups/shared" }
      type: string
      kind: text
      normalization: { trim: true }
      length: { min: 0, max: 100 }
```

`normalization` is optional. When absent, it declares no transformation. Initially its only
supported shape is `{ trim: true }`, valid only for `kind: text`. Trimming means removing
leading and trailing characters from this fixed Unicode White_Space set before checking
value constraints: U+0009–U+000D, U+0020, U+0085, U+00A0, U+1680, U+2000–U+200A,
U+2028, U+2029, U+202F, U+205F and U+3000. Internal whitespace is preserved. U+FEFF and
U+200B are excluded; consumers must not substitute a language's broader or narrower
built-in whitespace definition without checking it.

Authoring declares the rule, compilation preserves it, and the Engine validates its shape.
Examples and defaults are not rewritten by these systems. Packs own generated application
normalization and validation; the metadata alone does not guarantee runtime enforcement.
Consumers implementing trimming apply it to present, non-null text values before their
length and pattern validation. Presence, nullability and array cardinality remain usage rules.

Python family alternatives compile into independent, fully resolved ordinary properties.
Dotted names retain the explicit `group` reference above; they do not introduce implicit groups
or a property-family registry. Canonical name collisions are rejected before compiler output
can overwrite a declaration. Standard pack naming conventions still apply; use explicit
alternative names when a pack's generated symbols would otherwise collide.

## Temporal properties

Dates, times, instants, durations, intervals, year-month, and month-day are first-class reusable temporal properties:

```yaml
properties:
  temporal:
    CreatedAt:
      kind: instant
      precision: millisecond

    MaintenanceWindow:
      kind: interval
      point:
        $ref: "#/properties/temporal/CreatedAt"
      range:
        min: PT5M
        max: PT2H
```

Temporal meaning is not encoded through a string-format fallback.

## Enum properties

Enums define reusable closed scalar sets with authored member keys and values:

```yaml
properties:
  enums:
    Status:
      values:
        active:
          value: active
        disabled:
          value: disabled
```

`ordered: true` makes declaration order semantic and enables ordering operations.

Python authoring can register an enum class with `@group.property("Status", Property.enum)` (or a feature owner) and use that class in `Field(Status)`. The decorator preserves Python class identity and emits the same existing enum property contract as explicit handle registration; it adds no enum-class registry to Runtime IR. See [enum registration](../authoring/python.md#enum-class-registration).

## Composite properties

Composites define reusable structured values without making them entities:

```yaml
properties:
  composites:
    Money:
      fields:
        amount:
          kind: property
          $ref: "#/properties/primitives/Amount"
        currency:
          kind: property
          $ref: "#/properties/primitives/Currency"
```

Composite invariants reference named canonical Expressions. They are reusable value-level rules evaluated against the composite value rather than embedded anonymous rule objects:

```yaml
properties:
  composites:
    shared.Range:
      fields:
        min:
          kind: property
          $ref: "#/properties/primitives/shared.Number"
        max:
          kind: property
          $ref: "#/properties/primitives/shared.Number"
      invariants:
        - $ref: "#/expressions/shared.ValidRange"
```

The Expression owns the reusable rule; the Composite owns the fact that the invariant applies to its value.

## Literal, union, record, and tuple

These remain distinct reusable families:

```text
literal -> one exact scalar/null value
union   -> one explicitly named discriminated alternative
record  -> explicit key/value map meaning
tuple   -> fixed positional sequence meaning
```

Reusable unions are always discriminated:

```yaml
Identifier:
  discriminant: identifierKind
  members:
    byUuid:
      kind: reference
      $ref: "#/properties/primitives/Uuid"
    bySlug:
      kind: reference
      $ref: "#/properties/primitives/Slug"
```

With the default `representation: adjacent`, a canonical value uses the union's discriminant plus `value`:

```yaml
identifierKind: byUuid
value: 018f6f0d-7e6b-7c4c-bca2-4cc840e9d8f5
```

Use `representation: internal` when the discriminator and payload fields share one object.
Every member must reference a schema. Its effective fields, including inherited fields, must
leave the discriminator name free. For example, with discriminator `kind` and an `added` member
whose schema contains `title`, the wire value is `{"kind":"added","title":"Review"}`.

## Generic properties

Generic definitions and reusable applications share `properties.generics`:

```yaml
Page:
  kind: definition
  parameters:
    - name: T
  value: {}
```

```yaml
UserPage:
  kind: application
  $ref: "#/properties/generics/Page"
  arguments:
    - kind: reference
      $ref: "#/schemas/User"
```

Applications use positional arguments and must match the target definition's parameter count exactly.

## Direct unknown and dynamic

`unknown` and `dynamic` are direct field targets only:

```yaml
fields:
  providerPayload:
    kind: unknown

  runtimeMetadata:
    kind: dynamic
```

They are not reusable properties and cannot occur recursively inside `TypeExpression`.

## Field target contract

Canonical field kinds are:

```text
property
schema
unknown
dynamic
```

```text
property -> $ref required
schema   -> $ref required
unknown  -> $ref forbidden
dynamic  -> $ref forbidden
```

Presence, nullability, and arrays remain use-site semantics.

## Naming and compiler normalization

```text
Dryv-owned keys          lower_snake_case
Dryv-owned fixed values  lower-kebab-case
Authored identifiers     preserve exactly
External/reserved tokens preserve exactly
```

An Authoring implementation may expose idiomatic host-language names, but its compiler must emit canonical Runtime names and values explicitly. It must not recursively rename authored identifiers such as `moneyAmount`, `UserProfile`, `externalCustomerId`, or union member names.

Canonical references use `$ref`.

See:

- [Property context](../context/properties/primitive.md)
- [Canonical naming](naming.md)
- [Runtime IR](README.md)

## Authoring expectations

An Authoring SDK may provide ergonomic constructors and infer which canonical registry owns a declaration. The compiler remains responsible for producing the exact current Runtime contract and rejecting meaning that cannot be represented without hidden semantics.

## Pack expectations

Packs consume canonical property meaning directly. They may support, lower, bind, or explicitly reject a concept depending on target capability, but must not redefine it.

## Files

A primitive of `type: file` states what makes a file valid: `media_types` (`type/subtype` or `type/*`) and an optional `max_bytes`. Where the bytes are kept is application code, so a stored schema may not declare a file field. Over HTTP a file input travels as multipart or a bytes body, never in the address or in JSON.

```python
Attachment = group.property("Attachment", Property.file(PDF, DOCUMENT).size(max=megabytes(10)))
```

## JSON documents

A primitive of `type: json` says the value is itself a JSON document, optionally of a schema named by `document`. It is stored as a JSON column; how a request body is encoded is the transport's concern and needs no such property.

```python
Payload = group.property("Payload", Property.json(WebhookPayload))
```
