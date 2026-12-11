# Author meaning in TypeScript

Start with [Todo's contract](../../../../examples/todo/contracts/author.ts). Its project configuration selects `type: typescript`, the `contracts` directory and `author.ts` entrypoint. Use the checkout's supported toolchain with `bun run setup`.

The SDK import is `@dryvcode/author`. Registration returns handles that other declarations reference:

```ts
const todo = dryv.group({ name: "todo" });
```

```ts
Status: property.enum(["open", "done"]),
```

The second excerpt is an entry inside `todo.properties(...)`, not a standalone program. Read its surrounding contract for the imports and schema uses. The compiler resolves handles into canonical Runtime IR identities; property names and group ownership matter independently of where the source file lives.

Declare schema constraints, projections, operation inputs/outputs and facets as meaning. Packs decide whether they can implement that meaning. A declaration of a workflow, policy or transaction alone does not supply runtime execution or enforcement.

## Make and verify a change

Edit `examples/todo/contracts/author.ts`, then run:

```bash
bun run example todo generate
bun run example todo test
bun run example todo check
```

Generation runs pack actions and writes generated output; testing exercises the handwritten services and generated API. Update the relevant test when an approved behavior change alters its expected result. Do not weaken a failing assertion or change Engine contracts to accommodate an example without approval.

For compiler development, use `bun run source compiler typescript test`. For the complete runnable examples, use `bun run check:examples`. Compiler success and language typing do not independently prove Engine semantics or application enforcement.

Keep handwritten behavior in `app/` and `web/`. Keep every example contract statement explained, and follow [examples/AGENTS.md](../../../../examples/AGENTS.md). See [generation workflow](../../concepts/generation/workflow.md) for system boundaries and [the author package README](../../../../source/plugins/authoring/typescript/author/README.md) for SDK details.
