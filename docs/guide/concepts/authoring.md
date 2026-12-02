---
{
  id: DOC-GUIDE-CONCEPTS-AUTHORING,
  name: "Authoring",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code:
        [source/plugins/authoring/python, source/plugins/authoring/typescript],
    },
}
---

# Authoring

Authoring is where software meaning is declared in a host language. It then compiles into canonical Runtime IR. Authoring is a _frontend_ into Dryv meaning, never a competing authority.

```text
author source ─▶ Author SDK (typed handles) ─▶ Compiler ─▶ Authoring Protocol ─▶ Runtime IR
```

## Owns / never owns

| Authoring owns                                                         | Authoring never                            |
| ---------------------------------------------------------------------- | ------------------------------------------ |
| Language-native builders, typed handles, IDE support                   | Selects packs or templates                 |
| Early validation with source origins                                   | Chooses output paths or framework syntax   |
| Explicit relationships and composition helpers                         | Writes generated files                     |
| Deterministic identity, independent of object identity or import order | Serializes a private IR or owns IR loading |

## Rules

- **Declare once, reference by handle.** Name a thing once, then refer to it through typed handles. Canonical IR contains JSON Pointer `$ref`s, never host object identity.
- **Schema relations can reference declarations before registration.** A schema declaration's `.field(...)` returns a stable field handle. Relations can use it directly, or use a callback when the target is a forward or self reference. The schema still must be registered for compilation.
- **One session compiles one explicit graph.** A single `dryv.app(...)` remains valid. Coordinated apps use `dryv.project(...).apps(...)`; shared groups compile once and do not imply operation hosting. Use `app.group(...)` for app-first authoring or `app.groups(...)` to compose neutral groups. Explicit dotted group names are supported; local declaration names remain unqualified. The entrypoint can import ordinary modules, and every declaration records its caller's file, line and column.
- **Equivalent meaning, not identical syntax.** Python, TypeScript and future Rust authors can each use their language's strengths, but equivalent declarations must compile to equivalent IR.
- **Connected APIs don't change ownership.** Starting from a Schema handle to declare Operations is fine. Compilation still emits independent canonical records with explicit references.
- **Absence is absence.** Operations with no input don't need an empty Schema.
- **Origins aren't Sources.** Source-code provenance (`origins`) and schema-field value sources are separate concepts.
- **Generated roles aren't authored.** Authors don't declare DTOs, entities, controllers or pages. Packs produce those.

Storage indexes can use a named boolean expression as a predicate. The expression reads the
schema's `value` context, so the same declaration works in validation and generation:

```ts
const rules = group.expressions({
  Active: expression.equal(
    expression.context("value", "status"),
    expression.value("active"),
  ),
});

storage("subscriptions").indexes({
  fields: ["accountId"],
  unique: true,
  where: rules.Active,
});
```

Python authors pass the registered expression handle in the index mapping's `where` key.

## Compiler conformance

The compiler is the normalization boundary. See [naming](../../reference/ir/naming.md) for the rules every compiler must follow: snake_case keys, kebab-case values, identifiers preserved exactly, reject rather than guess.

Four version families are negotiated independently: the author SDK, the compiler, the Authoring Protocol, and Runtime IR.

## Where next

- How authored source runs and reaches the Engine: [execution](execution.md)
- Authoring systems: [Author](../systems/author.md), [Compiler](../systems/compiler.md)
