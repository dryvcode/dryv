# Generate and run your first application

Run the Todo example to see one TypeScript contract become a Python API, a SQLite schema and a browser client. You need a Git checkout, Bun, uv and git on your path. Run these commands from the repository root:

```bash
bun run setup --runtime bun --python-manager uv
bun run example:todo
```

This example runner requires Bun + uv. For generation with Node.js or Deno and
venv + pip, use the [starter CLI setup](../guides/operations/starter-cli.md#runtime-and-python-setup).

Open `http://127.0.0.1:8001/`, create a project and add a task. Open `/docs` on the same server to inspect and call the generated API. Ctrl+C stops the runner and its child processes. Use `PORT=9000 bun run example:todo` if port 8001 is occupied.

The command installs dependencies, trusts the example for local execution, generates output and bundles the page. Generation actions run formatters, install dependencies and check types; the first run needs network access. A temporary Engine starts when needed. No Platform account or Engine key is required.

## Find the source of each part

Read [the contract](../../../examples/todo/contracts/author.ts), then [the project configuration](../../../examples/todo/dryv.yaml). The `backend` activation writes `_generated/api/` and `_generated/db/`; `web` writes `_generated/web/`. Handwritten code in `app/` implements business behavior, and `web/` implements the page. Generated routers and types do not implement those services for you.

Inspect why a generated file exists:

```bash
bun run example todo why _generated/api/models/priority.py
```

The explanation identifies the backend pack, enum template and canonical `todo.Priority` subject, with source provenance where available. It comes from saved generation evidence; generate first.

## Change meaning and see the effects

In `examples/todo/contracts/author.ts`, find `Priority` and add a value:

```ts
Priority: property.enum(["low", "medium", "high", "urgent"]),
```

Regenerate:

```bash
bun run example todo generate
```

Inspect the Python enum, SQLite `CHECK` and browser enum under `_generated/`. Add the corresponding option to `web/index.html` and decide its sorting behavior in `app/services.py`: a generated enum does not redesign the handwritten interface.

Existing SQLite tables are not migrated. If you want to discard this example's data and recreate its schema:

```bash
bun run example todo reset
bun run example:todo
```

**Reset deletes `_generated/`, `.packs/` and `data/`, including your local Todo database.** Restore the original contract before checking the unchanged repository examples, or retain your intentional change and update its owning tests through the normal review process.

Check the application with `bun run example todo test`. The broader `bun run check:examples` also compares clean generations, checks strict types and starts both examples. Continue with [running examples](../guides/applications/running-examples.md) or the [first pack walkthrough](first-pack.md).
