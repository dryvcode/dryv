---
{
  id: DOC-GUIDE-SYSTEMS-AUTHOR,
  name: "Author",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-10-06,
      code:
        [
          source/plugins/authoring/python/author,
          source/plugins/authoring/typescript/author,
        ],
    },
}
---

# Author

**Purpose:** language-native APIs for describing software meaning before it becomes Runtime IR. Author and Compiler are separate systems, even when they're paired by language.

## Owns

- The public authoring API: builders, typed handles, host-language typing, IDE hints.
- Author-side validation for early feedback, with source origins.
- Explicit relationship construction and composition helpers that don't hide behaviour.

## Never

It never generates code, renders, selects packs, defines output paths, writes files, owns IR serialization, or defines framework-specific behaviour as meaning.

> Author defines meaning. Compiler translates. Runtime owns canonical meaning. Packs define representation.

## Properties

- Author state is temporary and discarded after compilation.
- Equivalent declarations produce equivalent IR, independent of builder object identity or irrelevant declaration order.
- Author-side validation never redefines Runtime rules. Final validation happens in Runtime.

## Implementations

| Language   | Location                                     | Package                  |
| ---------- | -------------------------------------------- | ------------------------ |
| Python     | `source/plugins/authoring/python/author`     | `dryv-author` (uv)       |
| TypeScript | `source/plugins/authoring/typescript/author` | `@dryvcode/author` (Bun) |
| Rust       | future                                       | —                        |

Concepts: [authoring](../concepts/authoring.md).

## Plugin developer workflow

A contributor can inspect and prove an Author/Compiler pair without first creating a user project:

```text
dryv author init .
dryv author inspect .
dryv author validate .
dryv author doctor .
dryv author test .
```

`author validate` sends `dryv.author.yaml` through the Engine-owned `AuthorManifest` contract and checks Client-visible package metadata against the validated manifest facts.

`author doctor` is the runtime-readiness layer. The Client resolves and launches the declared compiler, checks its reported version and verifies the first Authoring Protocol `provider-hello` frame against the manifest's implementation, protocol and Runtime IR declarations. Because it launches contributor-controlled code, normal workspace trust applies.

`author test` compiles a language-native conformance fixture through the existing Authoring Protocol ingestion path. By default the fixture is `fixtures/complete<language-extension>`. The expected result is not plugin-owned IR: the Engine compares the compiled Runtime IR semantic digest with Dryv's canonical `complete` scenario.

`author init` creates operational boundaries (`dryv.author.yaml`, `author/`, `compiler/`, package metadata and a fixture guide). It does not generate application meaning or create a second semantic model.
