---
{
  id: DOC-GUIDE-SYSTEMS-COMPILER,
  name: "Compiler",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-09-25,
      code:
        [
          source/plugins/authoring/python/compiler,
          source/plugins/authoring/typescript/compiler,
        ],
    },
}
---

# Compiler

**Purpose:** runs an Author implementation and translates authored definitions into the Authoring Protocol stream that Runtime ingests.

```text
Author definitions ─▶ Compiler ─ dryv.authoring/v1alpha1 (stdio JSONL) ─▶ Client bridge ─▶ API ─▶ Runtime ingestion
```

## Owns

- Loading and executing authored source in the project runtime.
- Translating definitions into canonical records, following the [naming rules](../../reference/ir/naming.md).
- Protocol and IR version negotiation (`compile-request` → `provider-hello`).
- Deterministic record emission: `begin` → `batch`… → `end`.
- Source provenance and typed compiler diagnostics.

## Never

It never generates code, chooses packs or destinations, renders, writes project files, bypasses Runtime ingestion, or treats its own output as accepted. Runtime validates everything and accepts or rejects it.

## Lifecycle

```text
compile-request ─▶ load entrypoint ─▶ execute author ─▶ begin ─▶ batches ─▶ end ─▶ exit
```

Failures (load, execution, translation, unsupported version, frame emission, non-zero exit) end the protocol cleanly. Runtime never accepts a build without a valid `end` barrier.

## Implementations

| Language   | Location                                       | Package                    | Executable |
| ---------- | ---------------------------------------------- | -------------------------- | ---------- |
| Python     | `source/plugins/authoring/python/compiler`     | `dryv-compiler` (PyPI)     | `dryv-py`  |
| TypeScript | `source/plugins/authoring/typescript/compiler` | `@dryvcode/compiler` (npm) | `dryv-ts`  |

Each implementation declares its author compatibility range, protocol versions and IR versions in `dryv.author.yaml`.
