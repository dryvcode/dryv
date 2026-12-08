---
{id: TSK-AF065C642B67,name: Starter CLI writes streamed artifacts as they arrive,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:31.067Z,updated_at: 2026-12-08T18:53:22.534Z,order: 15360,extra: {status_history: [{from: planned,to: completed,at: 2026-12-08T18:53:22.534Z}]}}
---

# Starter CLI writes streamed artifacts as they arrive

## Goal

Let the starter CLI use the streamed completion event so it writes files while generation continues, and keep it a simple TypeScript tool for quick tests and prototypes.

## Context

The Platform will ship its own CLI, so the starter CLI in `source/cli` only needs to stay correct and easy to read. It talks only to the Engine and must stay free of Platform login, Platform API calls and Engine keys. Once the Engine can stream artifacts and send compact evidence, the CLI should decode the path table, apply artifacts as they arrive, keep its dry-run and check modes, and still show live progress. Splitting the very large `program.ts` into command modules is optional cleanup, done only if it stays small and focused.

## Acceptance checklist

- [x] Accept the new frames and decode the path table in the client.
- [x] Write or diff artifacts as they arrive and keep `--dry-run` and `--check` exit codes.
- [x] Keep live progress output and `why` and `explain` working from stored evidence.
- [x] Run the CLI tests and typecheck and update the starter CLI guide.
- [x] Optionally split `program.ts` into command modules in a separate commit.

## Comments

### 2026-12-08T16:28:09.354Z · Alidantech

Done: the CLI already opts into stream_artifacts and decodes the path table; the collector now reports each completed artifact and the CLI shows a live 'received N artifacts' counter (TTY only, not with --json) in generate and the plan/diff path. Deliberately NOT done: writing files as they arrive. The conflict check against the baseline and the stale-delete computation need the full artifact set, so writing early would break the all-or-nothing guarantee. --dry-run and --check are untouched. Not done: splitting program.ts.

### 2026-12-08T18:20:08.084Z · Alidantech

why and explain read the stored evidence (explain.ts) and the completion event still carries evidence.trace when the top-level trace is omitted; the explain tests pass in the starter CLI suite. Writing files as they arrive stays not done on purpose (all-or-nothing conflict check), and splitting program.ts is not planned: it is a large optional refactor that should be its own change.

### 2026-12-08T18:44:23.560Z · Alidantech

Built the safe variant: current file content is read while artifacts stream in (CurrentContentPrefetch), and nothing is written until the whole set has arrived and passed the conflict check. Writing files before the format actions and the conflict check would put unformatted output on disk and break all-or-nothing, so writes stay after the run (project owner chose the safe design).

### 2026-12-08T18:53:22.381Z · Alidantech

Split program.ts (4545 lines) into 15 command modules under source/cli/src/cli/commands plus a 900-line program.ts that registers the commands. Mechanical move by declaration; the only behaviour touch was the module-level activeApiExplicit flag, now set through setActiveApiExplicit (an unused write-only _activeApiUrl was dropped). CLI tests, typecheck, biome and the import check pass.
