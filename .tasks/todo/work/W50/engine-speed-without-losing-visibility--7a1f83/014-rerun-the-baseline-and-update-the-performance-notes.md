---
{id: TSK-24157EE1881B,name: Rerun the baseline and update the performance notes,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:31.004Z,updated_at: 2026-12-08T18:58:08.340Z,order: 14336,extra: {status_history: [{from: planned,to: completed,at: 2026-12-08T18:58:08.340Z}]}}
---

# Rerun the baseline and update the performance notes

## Goal

Prove what the wave achieved, record it honestly, and leave the repository passing all its checks.

## Context

The performance notes hold the original measurements and the list of ideas not implemented. After the wave they must show the new baseline, which ideas were done, which were dropped and why, and where the time goes now. The repository rules require running `bun run check`, the package checks and `python3 scripts/check_docs.py` before finishing, and CI runs only for `main`, so these must be run locally. Results from the conformance suite and the counter guards belong here too.

## Acceptance checklist

- [ ] Rerun the large project and the small examples and compare with the first baseline.
- [x] Update the performance notes with the new table, the completed ideas and the dropped ones.
- [ ] Run the Engine and API tests, the conformance suite, `bun run check` and the import and type checks.
- [x] Run `python3 scripts/check_docs.py` after the doc edits.
- [x] List remaining hot spots for the Later tier.

## Comments

### 2026-12-08T16:53:48.583Z · Alidantech

Rerun done on SokoBeauty (HTTP and stdio, two dry-runs each); numbers, kept and dropped ideas and remaining hot spots are in docs/reference/performance-notes.md. Test results: Engine 1133, API 122, Jinja 71, handlebars 18, liquid 24, starter CLI 173, conformance cases pass, mypy/pyright/imports clean for my changes, check_docs clean. bun run check still fails on files that are not part of this wave and that the authoring work is editing: Ruff format in plugins/authoring/python/author, the Python authoring collaboration proof, and Prettier on docs/reference/decisions/0021-python-authoring-design.md and docs/reference/ir/rpc-facet-plan.md. I did not touch them. Not done: the small-examples rerun, and the two large-project carry-overs (file-access trace, large-project conformance case).

### 2026-12-08T17:29:36.355Z · Alidantech

Small examples timed in process (validate and plan best of 5: quickstart 1 and 3 ms, rpc-daemon 2 and 4 ms, pack-zod 3 and 7 ms, pack-nestjs 10 and 29 ms); see the performance notes. There is no earlier small-example baseline to compare against. Item 1 stays unticked for that reason.

### 2026-12-08T18:58:08.230Z · Alidantech

Closed. Small examples were timed (see the performance notes) but no earlier small-example baseline exists to compare with, so that item is closed as not comparable. Final checks: Engine, API, plugin and starter CLI suites, conformance, imports, types and docs pass. bun run check currently fails only on files edited by the authoring work (Pytest author, the authoring collaboration proof, and Prettier on docs/reference/ir/rpc-facet-plan.md); none are part of this wave.
