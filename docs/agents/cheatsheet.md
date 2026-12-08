---
{
  id: DOC-AGENTS-CHEATSHEET,
  name: "Cheatsheet",
  type: documentation,
  extra: { status: stable, updated: 2026-10-05 },
}
---

# Cheatsheet

## Documents

| File                             | Written by               | Version                | Spec                                        |
| -------------------------------- | ------------------------ | ---------------------- | ------------------------------------------- |
| author source (`*.py`, `*.ts`)   | project                  | —                      | [authoring](../guide/concepts/authoring.md) |
| `dryv.ir.yaml`                   | compiler or hand-written | `dryv.ir/v1alpha1`     | [ir](../reference/ir/README.md)             |
| `dryv.pack.yaml` + template tree | pack author              | `dryv.pack/v1alpha1`   | [packs](../reference/general/packs.md)      |
| `dryv.yaml`                      | project                  | `dryv/v1alpha1`        | [usage](../guide/concepts/usage.md)         |
| `dryv.author.yaml`               | authoring implementation | `manifestVersion: 1`   | [execution](../guide/concepts/execution.md) |
| `dryv.server.yaml`               | runtime/plugin owner     | `dryv.server/v1alpha1` | [servers](../reference/general/servers.md)  |

## Where to change what

| Change                            | Location                                                                                                                |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| IR shape or validation            | `source/engine/python/engine/src/dryv/engine/contracts/semantic`, `modules/semantic`                                    |
| Pack contract                     | `source/engine/python/engine/src/dryv/engine/contracts/generation/packs`, `source/schemas/dryv.pack.schema.json`        |
| Selection and planning            | `source/engine/python/engine/src/dryv/engine/modules/generation/planning`                                               |
| Context vocabulary and projection | `source/engine/python/engine/src/dryv/engine/contracts/generation/context`, `modules/generation/context`                |
| Template protocol                 | `source/engine/python/engine/src/dryv/engine/contracts/generation/templates/protocol.py`, `source/plugins/templating/*` |
| HTTP routes and sessions          | `source/engine/python/api/src/dryv/api/server`                                                                          |
| CLI commands                      | `source/apps/cli/src/cli`                                                                                               |
| Author APIs and compilers         | `source/plugins/authoring/{python,typescript}/{author,compiler}`                                                        |

## Checks

```bash
cd source/engine/python/engine && uv run ruff check . && uv run mypy && uv run pytest
cd source/engine/python/api    && uv run ruff check . && uv run mypy && uv run pytest
cd source/apps/cli             && bun run check
python3 scripts/check_docs.py
python3 scripts/check_capabilities.py
```
