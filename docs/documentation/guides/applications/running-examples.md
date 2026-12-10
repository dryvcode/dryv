# Run, inspect and reset the examples

The public examples are [Todo](../../../../examples/todo/README.md), authored in TypeScript, and [Store](../../../../examples/store/README.md), authored in Python. Each combines the backend and web packs with handwritten services and a page.

```bash
bun run setup
bun run example:todo
# Or, after stopping Todo:
bun run example:store
```

Todo serves port 8001; Store serves 8002. Both bind to loopback and serve `/` and `/docs`. `PORT=9000 bun run example:store` changes the application's port. `--open` requests opening the browser. Ctrl+C stops child processes.

| Command                                                      | Effect                                                                       |
| ------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `bun run example todo install`                               | Install Python and browser dependencies                                      |
| `bun run example todo generate`                              | Refresh local pack copies, trust, generate with actions, bundle the page     |
| `bun run example todo test`                                  | Install, generate, run pytest and check TypeScript                           |
| `bun run example todo check`                                 | Install, check handwritten style, generate and check Python/TypeScript types |
| `bun run example todo check --fix`                           | Also rewrite fixable handwritten formatting/lint issues                      |
| `bun run example todo why _generated/api/models/priority.py` | Read saved generation evidence for one output                                |
| `bun run example todo reset`                                 | Delete generated files, copied packs and local database data                 |

Replace `todo` with `store` for the other application. **Reset permanently removes this example's local `data/` directory.** It leaves contracts, services, tests and page sources intact.

## Know what is written

`_generated/` belongs to generation; `.packs/` is refreshed from `examples/packs/`; `data/` contains SQLite runtime data. None belongs in Git. Fix wrong generated output at the contract or template, then regenerate.

Generation actions can install dependencies and update package manifests or lockfiles. They run local tools and require network access on a cold cache. The example runner explicitly grants workspace trust. Use these commands only on a checkout whose contracts, packs and actions you have reviewed.

The source-checkout Engine supplies Jinja, Liquid and Handlebars needed here. The published Engine image bundles Jinja and Handlebars; these backend examples also require Liquid and do not run against that image unchanged.

## Understand the limits

These applications have no schema migrations. SQLite `CREATE` statements do not update an existing table after a contract change. Reset only when you accept losing example data.

Store's fixed demo tokens are not production authentication. Its authorization decisions, SQL queries and transaction implementation are handwritten. Declared events, workflows and schedules do not execute. Read [Store's capability matrix](../../../../examples/store/README.md#what-the-contract-covers-and-what-actually-runs) before treating any declaration as enforced behavior.

Run `bun run check:examples` for clean generation comparisons, strict checks, tests and HTTP startup smoke checks. Those checks do not automate every browser interaction. See [troubleshooting](../operations/troubleshooting.md) for failures.
