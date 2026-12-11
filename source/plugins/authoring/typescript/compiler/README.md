# @dryvcode/compiler

Compiles TypeScript author definitions into the existing Dryv Authoring Protocol. It does not generate application code or require a Platform client. Node.js 22.18+, Bun or Deno loads erasable TypeScript syntax.

```bash
npm install -D @dryvcode/author @dryvcode/compiler
npx dryv-ts doctor ./contracts/author.ts
```

The project entrypoint exports an application or explicit project composition. Use the [TypeScript guide](../../../../../docs/documentation/guides/authoring/typescript.md), [compiler architecture](../../../../../docs/documentation/concepts/authoring/typescript-compiler.md) and runnable [Todo](../../../../../examples/todo/README.md). The starter CLI runs from this checkout with `bun run dryvx` or the built JavaScript client under Node, Bun or Deno. See [runtime setup](../../../../../docs/documentation/guides/operations/starter-cli.md#runtime-and-python-setup) for supported versions and import limitations.

From the repository root, build the author before the compiler when running by hand: `bun run source author typescript build`, then `bun run source compiler typescript build`. Run `bun run source compiler typescript test`. Version equality does not establish that linked build output is current.

## Test organization

Tests group execution, protocol, mapping and integration evidence under `tests/`. Reusable file inputs stay in fixtures; helpers preserve typed scenario inputs and explicit resource cleanup.
