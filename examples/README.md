# Dryv examples

Start with [quickstart](projects/quickstart/README.md), then explore shared groups, stores and application participation in [coordinated](projects/coordinated/README.md).

There are exactly three packs:

| Pack                                               | Demonstrates                                                                                             |
| -------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| [fastapi-backend](packs/fastapi-backend/README.md) | Pydantic models, abstract services and HTTP router factories; application code supplies implementations. |
| [zod](packs/zod/README.md)                         | TypeScript validation schemas and inferred types.                                                        |
| [postgresql](packs/postgresql/README.md)           | Rendering Engine-planned migration operations; activated through `migrations.pack`.                      |

Projects share these packs rather than embedding copies. Run `bun run setup` first. Preparation captures production Python contracts through the actual compiler subprocess, validates Runtime IR, checks repeat compilation, and checks equivalent TypeScript roots where present. It writes IR and pack sources into an unused scratch directory; existing directories are never overwritten.

```bash
bun source/sdk/checks/examples.ts                       # typing, compilation and language parity
bun run check:examples                                 # also pack fixtures and repeat generation
```

Generated output belongs in the scratch directory. `--verify-generated` renders each project twice and checks that its generated files are byte-identical. Pack fixtures additionally check generated Python and TypeScript consumers.

The former capability matrices and negative typing cases are regression fixtures under the Python compiler's `tests/consumers`, not extra public projects. Engine conformance packs and CLI journey inputs live under their owning tests. The retained capability inventory and independent semantic baselines remain there.

Other pack implementations are maintained in the separate [packs repository](https://github.com/dryvcode/packs). Before removal, each retired example was matched to an existing counterpart or preserved as source under that repository's `archive/dryv-examples`. Those archives are not active catalogue entries or publication claims.
