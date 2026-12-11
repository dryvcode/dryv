# Contributor commands

Run from the repository root after `bun run setup`.

| Task                        | Command                                                 |
| --------------------------- | ------------------------------------------------------- |
| Full local gate             | `bun run check`                                         |
| Pack and application proofs | `bun run check:examples`                                |
| Documentation               | `bun run check:docs`                                    |
| Component actions           | `bun run source`                                        |
| Engine/API                  | `bun run source engine test`, `bun run source api test` |
| Starter CLI                 | `bun test --cwd source/cli`                             |
| Python imports and types    | `bun run check:imports`, `bun run typecheck:python`     |
| Repository tooling tests    | `bun run test:orchestration`                            |
| Format/check                | `bun run format`, `bun run format:check`                |

Use [tooling](tooling.md) for launchers and check implementation, and [coding rules](coding.md) before editing. There is no Platform checkout or task-tool prerequisite.
