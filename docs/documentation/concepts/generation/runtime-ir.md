# Runtime IR

Canonical Runtime IR is the semantic centre of Dryv. It's the only thing that says what the described software _means_. The exact shape is in [spec/ir](../../reference/ir/README.md), and a complete example is `source/engine/python/engine/tests/fixtures/ir/flagship.ir.yaml`.

## Properties of the IR

- **Neutral.** It doesn't depend on any language, framework, runtime, transport or storage engine.
- **One model, several encodings.** JSON, JSONL and YAML all carry the same meaning. Equivalent meaning normalises to one canonical serialization and one semantic digest.
- **Stable identity.** Identity never depends on object identity, process registries, import order or generated filenames.
- **Explicit relationships.** Relationships are typed `$ref`s and port refs, never naming conventions.
- **Readable.** A person should be able to read the IR directly.

## Authored facts versus derived facts

Only forward relationships are authored. The Engine derives reverse indexes on demand.

```text
authored:  CreateUser emits UserCreated
derived:   UserCreated → emitters [CreateUser]
```

Derived facts are never written back into authored state.

## One Schema concept

A Schema is used everywhere typed structure is needed: operation ports, event payloads, workflow ports and nested fields. There's no `EventPayloadSchema` or `RequestSchema`. Packs can generate distinct request and response representations from one Schema. Projection purpose and schema role have different meanings; use the current typed selection and projection contracts.

Schema extension is single-base, acyclic and non-mutating. The Engine can expose both the direct Schema and the effective (inherited) Schema, and it tracks where each field came from.

## Closed typed facts

When a capability affects meaning or generation, it gets a typed contract, not a metadata bag. Examples are HTTP facet bindings, storage facets and execution settings (timeout, retry, cache, transaction).

## Current modeling boundaries

Storage facets include typed indexes, references, constraints and partitioning. Queries and logical stores are canonical declarations; a pack's target mapping determines what becomes executable database structure. Current backend examples use SQLite and intentionally support only a subset. Read [the backend reference](../../reference/packs/backend.md) before assuming that an authored constraint is enforced by generated SQL.

Schema invariants describe one value at a time. Cross-row uniqueness, multi-write atomicity and cycle prevention need the appropriate storage/query/operation contracts plus an implementation that enforces them. Geometry has typed contracts; an `unknown` field does not stand in for their spatial meaning. Runtime acceptance does not prove a pack implements every accepted declaration.

## Validation scope

Runtime validation checks meaning: identities, reference kinds, ownership, inheritance cycles, overrides, port bindings, query operator legality, defaults against types, and workflow and view wiring. It doesn't check that generated code compiles. That's the job of target toolchains and pack tests.

## Versioning

Serialized IR always carries `version: dryv.ir/v1alpha1`. Readers reject unsupported versions instead of guessing. The Runtime loader never converts retired shapes.
