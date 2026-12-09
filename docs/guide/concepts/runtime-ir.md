---
{
  id: DOC-GUIDE-CONCEPTS-RUNTIME-IR,
  name: "Runtime IR",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/semantic,
          source/engine/python/engine/src/dryv/engine/modules/semantic,
        ],
    },
}
---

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

A Schema is used everywhere typed structure is needed: operation ports, event payloads, workflow ports and nested fields. There's no `EventPayloadSchema` or `RequestSchema`. Packs can generate distinct request and response representations from one Schema. Selection filters can use `role: request | response`.

Schema extension is single-base, acyclic and non-mutating. The Engine can expose both the direct Schema and the effective (inherited) Schema, and it tracks where each field came from.

## Closed typed facts

When a capability affects meaning or generation, it gets a typed contract, not a metadata bag. Examples are HTTP facet bindings, storage facets and execution settings (timeout, retry, cache, transaction).

## Current modeling boundaries

Storage facets describe primary keys and ordinary, unique, or predicate (partial) indexes. An index
predicate is a boolean expression over the owning Schema's `value` context. The Engine validates
its field references and result type, then projects the full expression and a bounded target-neutral
form for packs. The TypeORM example pack renders supported forms; opaque forms are omitted with a
generated comment. Other persistence packs must consume the projected predicate to preserve it. Composite foreign keys
and exclusion constraints remain unmodeled. Engine validation can prove that a relation target
resolves and has a compatible type; it cannot prove that a persistence pack will create a database
foreign key. That also depends on the target Schema being included in the generated storage
composition and on the pack supporting the mapping.

Schema invariants describe one value at a time. They cannot enforce uniqueness across rows, prevent
cycles across records, guarantee non-overlapping intervals, or make multiple writes atomic. Those
requirements need a transaction-aware operation or a persistence constraint supported by the target
pack. The IR also has no spatial property contract: `unknown` leaves spatial type, SRID, and spatial
operations unspecified, even if a pack stores the payload in a generic column such as JSONB.

## Validation scope

Runtime validation checks meaning: identities, reference kinds, ownership, inheritance cycles, overrides, port bindings, query operator legality, defaults against types, and workflow and view wiring. It doesn't check that generated code compiles. That's the job of target toolchains and pack tests.

## Versioning

Serialized IR always carries `version: dryv.ir/v1alpha1`. Readers reject unsupported versions instead of guessing. The Runtime loader never converts retired shapes.
