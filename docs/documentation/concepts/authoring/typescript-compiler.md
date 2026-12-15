# @dryvcode/compiler

Compiler provider for the TypeScript Dryv Author. Its `dryv-ts` command runs on Node.js 22.18+ (native type stripping) or Bun.

It loads a TypeScript authoring entrypoint, validates the implementation-specific Author representation, resolves registered declaration identities, and explicitly lowers authored meaning into `dryv.authoring/v1alpha1` records that conform to canonical `dryv.ir/v1alpha1` meaning.

The compiler does not generate application code, choose packs, write project files, derive effective Runtime scope, or define a TypeScript-specific semantic model.

## Entrypoint

A TypeScript authoring entrypoint default-exports a Dryv App composed from Groups:

```ts
import { dryv, field, property, schema } from "@dryvcode/author";

const shared = dryv.group({ name: "shared" });
const values = shared.properties({ Id: property.string.uuid() });

const users = dryv.group({ name: "users" });
users.schemas({
  User: schema({ id: field(values.Id) }),
});

export default dryv.app({ name: "example" }).groups(shared, users);
```

Groups retain full authoring definitions. Registration returns lightweight refs. The compiler consumes the App snapshot and resolves those stable identities explicitly.

## Runtime Author package

The compiler resolves `@dryvcode/author` from the project being compiled. `dryv-ts doctor` reads the installed package's version and `AUTHOR_REPRESENTATION_VERSION`; compilation then checks the loaded Author version and representation against the compiler's declared compatibility before lowering it. A missing or incompatible project Author package is reported as an error. The compiler package's `workspace:*` Author dependency is for repository builds and tests; it is not a published runtime version range. See `src/execution/environment.ts`, `src/validation/compatibility.ts`, and `package.json`.

## Qualification boundary

AuthorState keeps Group scope and local registration keys separate:

```text
schemas
  users
    User

properties.primitives
  shared
    Id
```

The compiler alone qualifies canonical names:

```text
users + User -> users.User
shared + Id  -> shared.Id
```

Runtime registries remain flat:

```text
schemas["users.User"]
properties.primitives["shared.Id"]
```

References therefore become:

```text
#/schemas/users.User
#/properties/primitives/shared.Id
```

Different Groups may reuse a local declaration name. Parent Group ancestry does not participate in declaration identity.

## Identity resolution

The compiler constructs a registry index from the composed App and Groups. Every reusable reference must resolve to exactly one declaration of the expected kind.

It rejects:

- unregistered references;
- duplicate declaration identities;
- kind mismatches;
- malformed scoped AuthorState;
- generic application arity mismatches;
- invalid projection selections;
- ambiguous field-local source output selection;
- canonical references that cannot be represented.

There is no fallback parser for retired AuthorState shapes.

## Properties

The compiler emits exactly the canonical reusable Property registries:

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

Their stream record kinds are:

```text
property-primitive
property-enum
property-composite
property-literal
property-union
property-record
property-tuple
property-generic
property-temporal
```

`unknown` and `dynamic` are intrinsic targets. They remain inline and never produce reusable records.

Property helper spelling is normalized only where canonical Runtime vocabulary requires it, for example:

```text
multipleOf -> multiple_of
replacedBy -> replaced_by
```

Generic definitions and applications both lower into `properties.generics`, discriminated by canonical `kind`.

## Expressions

Expressions are first-class registered declarations. The compiler lowers the closed Dryv expression vocabulary and registered Expression refs.

Examples include:

- comparison nodes with `left` / `right`;
- arithmetic/logical nodes with ordered `values`;
- `not` with `value`;
- context references `{ context, path }`;
- temporal functions such as `now`, `in-time-zone`, `date`, `instant`, and `year-month`.

Registered Expression refs are preserved for Policy rules, temporal dynamic bounds, Schema defaults, and composite invariants. Expressions are never evaluated by the compiler.

## Policies

Policy context values lower from registered Property/Schema refs. A Policy rule lowers from a registered boolean Expression ref.

Operation scopes lower from explicit persisted Schema-field references and named values from Policies. The compiler resolves those references to canonical JSON Pointers and sorts bindings deterministically. Runtime validation checks the Policy attachment and type relationship; compilation does not evaluate the Policy or construct persistence queries.

```ts
const policies = users.policies({
  CanRead: policy()
    .requires({ actor: schemas.User, resource: schemas.User })
    .provides({ id: values.Id })
    .rule(expressions.CanReadRule),
});
```

The compiler does not reinterpret Policies as framework guards, middleware, or auth configuration.

## Schemas

Schema lowering follows the hardened Runtime contract directly.

### Flat fields

There is no canonical field `usage` wrapper.

Authored:

```ts
field(values.Email).optional().nullable().array({ min: 1 });
```

Canonical:

```yaml
kind: property
$ref: "#/properties/primitives/shared.Email"
optional: true
nullable: true
array:
  min: 1
```

The same flat structural shape is used for composite fields where applicable.

### Query capabilities

Authoring can request query capability using idiomatic TypeScript names or `filter: "*"`. The compiler resolves the valid capability set for the field target/usage and emits canonical operator spelling.

Examples:

```text
startsWith -> starts-with
notEqual   -> not-equal
isNotNull  -> is-not-null
```

Invalid query capabilities are rejected before emission.

### Effective field references

Schema semantic references are emitted as effective field references:

```yaml
$ref: "#/schemas/users.User"
field: id
```

The compiler never lowers relation/source semantics to physical pointers such as `#/schemas/.../fields/id`.

### Relations and related fields

Forward `relation` and reverse `related` semantics preserve registered Schema field identity and canonical lifecycle/cardinality vocabulary.

Normal relation cycles are not flattened or guessed by the compiler. Runtime validation owns deeper semantic constraints such as cascade-cycle validity.

### Field-local sources

There is no root `sources` registry and no `source` stream record kind.

Authoring:

```ts
field(values.Status).sources({
  choices: source.options(operations.ListStatuses),
});
```

Canonical meaning is emitted under that field:

```yaml
sources:
  choices:
    purpose: options
    operation:
      $ref: "#/operations/users.ListStatuses"
    output: statuses
```

If an authored source omits `.output(...)`, the compiler infers it only when the referenced Operation has exactly one output. Otherwise compilation fails rather than guessing.

Source input bindings lower as explicit discriminated forms:

```yaml
kind: value
```

or:

```yaml
kind: field
value:
  $ref: "#/schemas/users.User"
  field: tenantId
```

### Storage facets

There is no root `storage` registry and no `storage` stream record kind.

Authoring storage helpers lower only into:

```text
schema.facets.storage
```

Example canonical output:

```yaml
facets:
  storage:
    name: users
    kind: persistent
    primary_key: [id]
    indexes:
      - fields: [email]
        unique: true
```

The compiler preserves storage as Schema semantics; it does not create a second Storage declaration identity.

### Projection resolution

TypeScript projection selectors are Author-only conveniences. The compiler resolves them against effective source fields and emits an explicit Runtime `projection.fields` map.

Authored:

```ts
projection(users.User)
  .purpose("read")
  .pick("id", "email")
  .rename({ email: "contactEmail" })
  .usage({ email: { optional: true } });
```

Canonical:

```yaml
projection:
  source:
    $ref: "#/schemas/users.User"
  purpose: read
  fields:
    id:
      from: id
    contactEmail:
      from: email
      optional: true
```

Resolution includes inherited source fields without flattening those inherited fields into the source Schema record. The compiler rejects projection-from-projection, unknown selectors, duplicate output names, projection/local-field collisions, projection inheritance, abstract projections, and projection storage facets. Runtime validation remains responsible for deeper purpose-specific semantics.

## Universal semantic metadata

For hardened Runtime contracts that support it, the compiler lowers:

```text
tags
explanations: [{ kind, text }]
```

This currently applies to Application, Group, Policy, Schema, Schema fields, and composite fields. Empty metadata is omitted. The compiler does not fabricate universal metadata support for Properties or Expressions.

## Declared scope

The compiler preserves declared Group/Application scope:

- parent Group;
- scope policies;
- HTTP roots;
- App Group composition;
- App policies;
- features, surfaces, view-owned presentations, themes, stores, and queries.

It does not compute accumulated/effective scope. That belongs to Runtime inspection.

## Temporal lowering

Temporal declarations produce `property-temporal` records. Static authoring component objects are normalized to canonical temporal strings, while registered Expression refs remain references.

Supported canonical kinds include:

```text
date
time
date-time
instant
zoned-date-time
duration
interval
year-month
month-day
```

An interval point is a registered temporal Property reference. Nonexistent or ambiguous zoned local times fail rather than being guessed.

## Canonical naming

The compiler explicitly maps Dryv-owned TypeScript spelling to canonical Runtime spelling.

Examples:

```text
timeZone            -> time_zone
primaryKey          -> primary_key
rateLimits          -> rate_limits
maxAttempts         -> max_attempts
startsWith          -> starts-with
greaterThanOrEqual  -> greater-than-or-equal
```

User-authored identifiers are preserved exactly. External standards such as HTTP methods, media types, paths, IANA zones, and opaque external identifiers retain their governed spelling.

Canonical references always use reserved `$ref`.

## Protocol records

Current semantic record kinds include:

```text
info
group
property-primitive
property-enum
property-composite
property-literal
property-union
property-record
property-tuple
property-generic
property-temporal
expression
schema
policy
failure
event
operation
view
workflow
surface
theme
store
query
feature
application
```

The compiler must never emit retired root record kinds:

```text
source
storage
```

## CLI

```bash
dryv-ts --version
dryv-ts doctor path/to/authoring/app.ts
dryv-ts compile path/to/authoring/app.ts
dryv-ts stdio
```

`stdio` reserves stdout for JSONL protocol messages. Human diagnostics go to stderr. Semantic digests exclude source provenance.

## Architecture

- `execution/` loads authored TypeScript Apps;
- `validation/` validates AuthorState;
- `mapping/context/` owns identity/effective-field resolution;
- `mapping/` performs explicit canonical lowering;
- `protocol/` owns JSONL contracts/streaming/digests;
- `cli.ts` adapts the compiler to CLI usage.

Runtime IR remains the only semantic authority.

## Development

From the repository root, install the Bun workspace once with `bun install`. Then run the compiler's targeted commands through the root dispatcher:

```bash
bun run source author typescript check
bun run source compiler typescript typecheck
bun run source compiler typescript test
bun run source compiler typescript build
```

The Compiler builds the TypeScript Author package before type checking or building because it imports Author's generated declarations. The root workspace already links dependencies, so package commands do not run a nested install.
