# Todo

Projects with tasks, in your browser, saved in a local SQLite file. One TypeScript contract describes it; Dryv generates the API, the database schema and the browser client.

## Run it

From the repository root:

```bash
bun run setup          # once
bun run example:todo   # generates, starts, prints http://127.0.0.1:8001
```

The page is at `/`, the interactive API page at `/docs`. Data is kept in `data/todo.db`. Ctrl+C stops it; `PORT=9000 bun run example:todo` uses another port.

## Files

| File                            | What it is                                                                                | Written by |
| ------------------------------- | ----------------------------------------------------------------------------------------- | ---------- |
| `contracts/author.ts`           | The whole application: values, tables, requests, operations. Every statement is commented | you        |
| `dryv.yaml`                     | Which packs read the contract, and where their output goes                                | you        |
| `app/services.py`               | What each operation does, with parameterised SQL                                          | you        |
| `app/database.py`               | Opens SQLite and applies the generated schema                                             | you        |
| `app/main.py`                   | Mounts the generated routers and serves the page                                          | you        |
| `web/index.html`, `web/main.ts` | The page, in plain TypeScript                                                             | you        |
| `tests/`                        | Every operation over HTTP, and the generated client against a real server                 | you        |
| `_generated/api/`               | Pydantic models, abstract services, FastAPI routers                                       | Dryv       |
| `_generated/db/schema.sql`      | SQLite tables, keys, checks and indexes                                                   | Dryv       |
| `_generated/web/`               | Zod schemas and a typed fetch client                                                      | Dryv       |

`_generated/`, `data/` and `.packs/` are not committed. `.packs/` is a copy of [`examples/packs`](../packs), refreshed on every generation, because a project can only use packs inside its own folder.

Things to look for:

- The rule "the start date is not after the due date" is written once. Pydantic, Zod and a SQL `CHECK` all enforce it, and the page shows its message under the field.
- A projection (`TaskCreate`, `TaskUpdate`) reuses the fields and rules of `Task`.
- "Optional" and "nullable" differ: `priority` may be left out of a new task but not sent as `null`; `dueOn` may be both.
- `NotFound` is declared in the contract. The service raises it, the API answers 404, and the client reports it as a typed failure.

## Change a field and regenerate

1. In `contracts/author.ts`, add a priority:

   ```ts
   Priority: property.enum(["low", "medium", "high", "urgent"]),
   ```

2. Regenerate:

   ```bash
   bun run example todo generate
   ```

   Exactly three files change, one per language:

   ```
   modify: _generated/api/models/priority.py, _generated/db/schema.sql, _generated/web/schemas/priority.enum.ts
   ```

3. Ask why a file exists, and which declaration it comes from:

   ```bash
   bun run example todo why _generated/api/models/priority.py
   ```

   It names the pack (`backend`), the template (`enum`) and the subject (`#/properties/enums/todo.Priority`). This is `dryvx why`, run with the example's packs in place.

4. Offer the new value on the page by adding `<option value="urgent">Urgent</option>` in `web/index.html`, then decide where it sorts in `SELECT_TASKS` in `app/services.py`.

5. There are no migrations, so an existing database keeps the old `CHECK`. Start again with:

   ```bash
   bun run example todo reset   # deletes _generated/ and data/
   bun run example:todo
   ```

## Test and check

```bash
bun run example todo test          # generate, run the tests, check types
bun run example todo check         # format, lint and type check what you wrote
bun run example todo check --fix   # and fix what can be fixed
```

## Limits

This is an example, not a production setup: there is no sign-in, no paging and no schema migration. Projects cannot be renamed or deleted.
