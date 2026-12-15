# CLI interaction and automation

The included starter CLI (`bun run dryvx <command>`) exposes project operations through human output, guided prompts, a full-screen terminal interface and CI/automation JSON. The published Platform CLI is maintained separately. Commands below use the executable name `dryv` shown in starter help; prepend `bun run dryvx` instead when running from this checkout.

The interaction surface never becomes a second semantic authority.

```text
explicit args / flags
guided prompt
full-screen TUI
CI / agent JSON
        ↓
same Dryv command and Client/API/Engine contracts
```

## Machine result envelope

Machine-facing CLI results use:

```text
dryv.cli.result/v1alpha1
```

Shape:

```json
{
  "version": "dryv.cli.result/v1alpha1",
  "operation": "validate",
  "status": "valid",
  "code": null,
  "result": {}
}
```

`operation` is the stable operation identifier used by the CLI parity registry.

`status` is the operation outcome.

`code` is null for ordinary successful/expected results and contains a stable diagnostic code when automation must branch on an error or unmet precondition.

`result` contains the complete operation-specific facts. Human output is a presentation of the same facts; agents must not parse human terminal rendering.

Generation uses the same envelope. Its result contains the complete structured event stream and final generation verdict.

`generate` and `apply` report an empty conflict list after a successful `--conflicts overwrite` run.
The applied digest becomes the new receipt baseline for each overwritten file.
`plan` and generation previews honor an explicit overwrite in their reports. Apply a saved
plan with `dryv apply <plan-id> --conflicts overwrite` to use that policy when writing files.

## Stable CLI diagnostic codes

Current Client-level codes include:

| Code                         | Meaning                                                                        |
| ---------------------------- | ------------------------------------------------------------------------------ |
| `DRYV_INPUT_REQUIRED`        | Required user/automation input or approval was not supplied.                   |
| `DRYV_ARGUMENT_ERROR`        | CLI argument syntax/value was invalid.                                         |
| `DRYV_OPERATION_FAILED`      | An operation failed before a more specific typed code was available.           |
| `DRYV_NOT_FOUND`             | The requested Client-visible resource/evidence was not found.                  |
| `DRYV_TRUST_REQUIRED`        | Local workspace trust is required before project-controlled execution.         |
| `DRYV_PLAN_STALE`            | A saved plan no longer satisfies its target or generation-input preconditions. |
| `DRYV_MANAGED_CONFLICT`      | Apply found managed files with both manual drift and a new definition change.  |
| `DRYV_UNDO_STALE`            | Managed output changed after apply, so undo is unsafe.                         |
| `DRYV_CONFIGURATION_INVALID` | Validation found invalid Dryv configuration/input.                             |
| `DRYV_TUI_INPUT_REQUIRED`    | Full-screen mode requires an interactive terminal.                             |

Engine/API diagnostics retain their own canonical codes inside operation results. The CLI does not rename semantic diagnostics.

## Interaction policy

For any value required by an operation:

```text
explicit value
  → use it

missing + interactive TTY + input enabled
  → prompt

missing + --no-input
  → fail with stable machine/human diagnostic

missing + non-TTY / CI
  → fail; never wait for input
```

`--yes` approves a known operation or environment mutation. It never invents missing semantic/configuration values.

`--no-input` propagates through authoring preparation and environment requirements. A dependency/provider requirement therefore cannot unexpectedly prompt merely because stdin happens to be a TTY.

## JSON rules

For commands registered in `CLI_OPERATION_PARITY`:

- `--json --no-input` never opens a prompt;
- stdout contains one JSON document;
- human decorations and ANSI output are absent from stdout;
- generation diagnostics/action failures are retained as structured events rather than separately printed;
- unhandled CLI/network/environment failures are wrapped in the machine envelope;
- missing required positional/option values are reported with stable Client diagnostic codes.

## Mutation rules

Interactive convenience never bypasses normal safety:

```text
trust
  ≠
approval
```

Workspace trust permits project-controlled executable behavior.

For normal interactive use, trust is requested automatically at the first operation that needs execution permission:

```text
trusted workspace
  → continue

fresh workspace + interactive TTY
  → explain execution categories
  → prompt "Trust this workspace and continue?"
  → persist local trust only when approved

fresh workspace + --no-input / JSON / CI
  → DRYV_TRUST_REQUIRED
```

Users do not need to run `dryv trust` before ordinary interactive commands. The explicit trust command remains available for automation, status and revocation.

A grant covers what was approved: `dryv.yaml` (actions, commands and pack sources), the resolution lock and the content of local packs. A change to any of them removes trust until it is granted again.

Another checkout can inherit a grant while those inputs are identical:

```text
dryv trust --from <trusted checkout> --root <new worktree>
```

The inherited grant ends when an input changes or the source grant is revoked, and it cannot be passed on. It is refused when a remote pack is not pinned to a commit. The new checkout also receives its own copy of the source's local checkpoints. Authoring code and scripts that commands call are not compared.

Mutation approval authorizes one known operation.

Saved-plan apply still validates generation-input and per-target preconditions. TUI actions call these same operations and cannot bypass them.

## Developer artifact commands

Pack development uses the same machine envelope and interaction policy:

```text
dryv pack init|inspect|validate|doctor|test [path]
```

`init` creates pack files. `doctor` checks renderer/action readiness; `test` may run Engine-resolved actions, so workspace trust applies even though the source artifact is not modified. Pack tests write generated output only to an isolated temporary harness.

The historical official-catalog validation is separate from local pack validation:

```text
dryv pack catalog validate
```

These pack commands have `--json` and `--no-input` parity entries. The starter CLI does not register `author` or `template-server` command groups; Engine authoring developer endpoints and renderer package checks are separate interfaces. Machine clients receive structured diagnostics/results and never need to scrape the human output.

## TUI parity

The full-screen interface is optional presentation state only.

Its current action IDs are entries in `CLI_OPERATION_PARITY` and map to normal commands:

| TUI operation      | Automation equivalent                       |
| ------------------ | ------------------------------------------- |
| `status`           | `dryv status --json --no-input`             |
| `validate`         | `dryv validate --json --no-input`           |
| `plan`             | `dryv plan --json --no-input`               |
| `generate.preview` | `dryv generate --dry-run --json --no-input` |
| `doctor`           | `dryv doctor --json --no-input`             |
| `pack.search`      | `dryv pack search --json --no-input`        |
| `server.info`      | `dryv server info --json --no-input`        |

A TUI-only mutation is prohibited.

## Agent boundary

AI agents receive no privileged Dryv semantic path.

The machine-facing CLI contract and underlying Client/API/Engine contracts are the bridge for agent tooling. The separate MCP/agent-connectivity roadmap may expose these operation IDs directly, but it must not:

- scrape terminal rendering;
- parse rich diff colors;
- infer semantic causes from generated source;
- bypass workspace trust, plan preconditions or approvals;
- create agent-only pack/IR/configuration meaning.

Humans, CI and agents converge on the same explicit `dryv.yaml`, Runtime IR, pack contracts, plans, evidence and receipts.
