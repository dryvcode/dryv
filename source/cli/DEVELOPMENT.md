# Developing the starter CLI

```bash
bun run setup
bun run source cli typecheck
bun run source cli test
bun run dryvx --help
```

- Entry point: `bin/dryv.ts` → `src/main.ts`. Commands are registered in `src/cli/program.ts`, `src/cli/developer-artifacts.ts` (pack commands) and `src/ir/command.ts`.
- Imports use the `#root/*` alias (this package) and never `../`. Shared helpers live in `shared/`.
- The CLI sends no credentials. The Engine has no authentication; do not add key, token or Platform code. `tests/starter.test.ts` fails if such code returns.
- The throwaway Engine is in `src/engine/throwaway.ts`; failure diagnostics that name the answering server are in `src/engine/probe.ts`.
- The pack catalogue location logic is `resolvePacksRepo` in `src/resources/catalog.ts`.
- The starter CLI uses the OS user folders under `dryvx`; see [local storage](README.md#local-storage). There is no separate development mode or `.dev` suffix.
- `DRYV_HOME` redirects cache and state together; `DRYV_STATE_HOME` overrides state, including trust records. Tests isolate storage in temporary folders.
