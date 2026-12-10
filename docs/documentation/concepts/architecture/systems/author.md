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

Concepts: [authoring](../../authoring/overview.md).

## Contributor checks

Run checks from the repository root:

```bash
bun run source author python test
bun run source compiler python test
bun run source author typescript test
bun run source compiler typescript test
bun run check:python-packages
```

Read the owning package README before changing its implementation. The authoring manifest declares compiler/provider compatibility; the Authoring Protocol negotiates versions and streams records for Runtime validation. Actual subprocess and installed-package checks are different evidence from unit tests.

The included starter CLI does not expose `author init`, `author doctor` or `author test` command groups. Use the component checks above; do not require a separately distributed client to contribute here.
