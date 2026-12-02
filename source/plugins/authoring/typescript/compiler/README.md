# @dryvcode/compiler

Compiles your `@dryvcode/author` definitions into Dryv's canonical Runtime IR. You normally never call it yourself: the `dryv` CLI and the VS Code extension run it for you.

## Install

```bash
npm install -D @dryvcode/author @dryvcode/compiler
npm install -g @dryvcode/cli
```

Requires Node.js 22.18+ or Bun. TypeScript is loaded directly, so use erasable syntax only (no `enum` or `namespace`).

## Use

1. Write definitions with [`@dryvcode/author`](https://www.npmjs.com/package/@dryvcode/author) and default-export an app or explicit `dryv.project(...).apps(...)` composition from `dryv/contracts/index.ts`.
2. Run `dryv build` to compile, or `dryv validate` to compile and check against the engine.

To check the setup by hand:

```bash
npx dryv-ts doctor ./dryv/contracts/index.ts
```

`doctor` reports the compiler and author versions and whether they are compatible. If they are not, install matching versions of both packages (this release works with `@dryvcode/author` `>=0.1.0 <0.2`).

## Troubleshooting

| Symptom                                | Fix                                                                |
| -------------------------------------- | ------------------------------------------------------------------ |
| Author package missing or incompatible | `npm install -D @dryvcode/author@latest @dryvcode/compiler@latest` |
| Syntax error on `enum` or `namespace`  | Use unions of string literals or plain objects                     |
| `DRYV_TRUST_REQUIRED`                  | Run `dryv trust` once in the project                               |

Docs: https://docs.dryvcode.com · Built-in guides: `dryv docs authoring`

Building your own compiler or integrating the stdio protocol? See `dryv author --help`.

When linking a checkout into another project, rebuild **both** packages after pulling source
changes: run `bun run build` from this compiler package, then `bun run smoke`. The smoke uses
the built provider to lower a read-backed transactional guard with a typed require step. `dryv-dev`
runs the CLI source; it does not rebuild separately linked compiler plugins. A version match alone
cannot detect stale build output from a checkout with the same package version.

For a parameterized read inside a guard, use `.queryFromInput(query, { missing: failure })` on
the read Operation when its input schema matches the query, and declare that failure with
`.failures(failure)`. Plain `.query(query)` requires
explicit parameter bindings; compilation alone does not prove Engine semantic validation.

A read Operation's output must be derived from that query, for example
`const outputs = group.schemas({ LevelDepth: schema.fromQuery(reads.DepthOf) })`.
A separately written schema with matching fields has a different contract identity and cannot
stand in for the derived read result. See `tests/fixtures/guard.ts` for the complete example: it
binds inputs, declares missing/guard failures, derives the read output and composes the check.
