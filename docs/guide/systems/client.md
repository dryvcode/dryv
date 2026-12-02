---
{
  id: DOC-GUIDE-SYSTEMS-CLIENT,
  name: "Client",
  type: documentation,
  extra:
    {
      status: stable,
      updated: 2026-10-05,
      code: [source/apps/cli, source/apps/vscode],
    },
}
---

# Client

**Purpose:** the user- and environment-facing system. It connects a caller and a workspace to the API. It is the only system with authority over the caller's machine.

## Owns

- Reading authorised workspace resources and building the virtual workspace.
- Advertising capabilities and executing Environment Protocol operations (`package.inspect`, `package.install`, `provider.ensure`, `process.spawn`) with approval.
- Launching Author Compilers and streaming their output to the API.
- Presenting diagnostics, plans, traces and diffs, and applying approved changes.

## Never

It never interprets IR, selects packs, decides context, chooses paths by convention, renders, or bypasses API/Engine contracts. The Engine decides _why_ environment work is needed; the Client does it.

## Implementations

|                 | CLI                                                    | VS Code                                                                    |
| --------------- | ------------------------------------------------------ | -------------------------------------------------------------------------- |
| Location        | `source/apps/cli`                                      | `source/apps/vscode`                                                       |
| Stack           | Bun + TypeScript                                       | VS Code extension host + TypeScript, built with Bun                        |
| Commands / UX   | `validate plan generate build watch info capabilities` | Activity Bar views, Problems, progress/cancel, diff preview, trace display |
| Workspace write | yes                                                    | yes, with approval                                                         |
| Process spawn   | yes                                                    | yes                                                                        |

A future MCP/agent adapter is planned as another Client implementation. It does not add a new architectural system. See [agent connectivity](../agent-connectivity.md).

A reusable internal TypeScript Client library may eventually be extracted if CLI, VS Code and MCP genuinely share orchestration logic. Such a library remains implementation detail inside the Client boundary; it cannot own semantic interpretation, selection, planning or cause attribution.

VS Code uses the same API contracts directly. It doesn't shell out to the CLI. Explanations the Engine doesn't provide are shown as unavailable, not inferred.

The same rule applies to future agent Clients: they consume API/Engine facts directly (or through shared Client-side orchestration), never scrape CLI text and never reconstruct semantic explanations independently.

## Failure

A Client fails explicitly when the API is unreachable, versions are incompatible, an operation is unsupported, approval is denied, a compiler fails, or changes can't be applied safely. It never partially applies a failed generation.

## Commands

```bash
cd source/apps/cli    && bun install && bun run typecheck && bun test
cd source/apps/vscode && bun install && bun run typecheck && bun test && bun run build && bun run package
```
