# @dryvcode/author

Typed TypeScript declarations for canonical Dryv meaning. The SDK does not generate files or require a Platform client.

```bash
npm install -D @dryvcode/author @dryvcode/compiler
```

Start with the [TypeScript guide](../../../../../docs/documentation/guides/authoring/typescript.md), [API reference](../../../../../docs/documentation/reference/authoring/typescript.md), and runnable [Todo](../../../../../examples/todo/README.md). From the repository root, use `bun run source author typescript test` for the owning tests.

## Test organization

Tests group properties, schemas, behavior, ownership and public API evidence under `tests/`. Reusable file inputs stay in fixtures; helpers preserve typed scenario inputs and explicit resource cleanup.
