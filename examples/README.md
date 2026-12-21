# Dryv examples

Two small applications you can run, and the two packs that generate them. Each has a web page, an interactive API page at `/docs` and a local SQLite file; no database server, account or key.

The default example runner starts a temporary Engine from this checkout on a free loopback port. This keeps the example and Engine in sync even if another checkout is running on port 8750. If you set `DRYV_API_URL` or `DRYV_CLI`, choose a version that matches this checkout.

| Example                  | Authored in | Shows                                                                                               |
| ------------------------ | ----------- | --------------------------------------------------------------------------------------------------- |
| [todo](todo/README.md)   | TypeScript  | One contract becoming an API, a database schema and a browser client. Start here.                   |
| [store](store/README.md) | Python      | Several domains, shared values, access rules, a transaction and two applications from one contract. |

```bash
bun run setup            # once
bun run example:todo     # http://127.0.0.1:8001
bun run example:store    # http://127.0.0.1:8002
```

## Packs

| Pack                               | Generates                                                                |
| ---------------------------------- | ------------------------------------------------------------------------ |
| [backend](packs/backend/README.md) | Pydantic models, abstract services, FastAPI routers and a SQLite schema. |
| [web](packs/web/README.md)         | Zod schemas, inferred types and a typed fetch client.                    |

Generated output goes to each example's `_generated/` and is never committed.

## Checks

```bash
bun run check:examples                       # pack fixtures, then both examples
bun source/sdk/checks/examples.ts todo       # one example
bun source/sdk/checks/packs.ts backend       # one pack
```

For each example the check copies it to two clean directories, generates both and compares them byte for byte, generates again expecting no change, typechecks contracts, handwritten and generated code strictly, runs the tests, and starts the application to request its page and `/docs`. It also fails if generated files are committed, or if the `_generated/` in your checkout differs from a fresh generation.

Other pack implementations are maintained in the separate [packs repository](https://github.com/dryvcode/packs).
