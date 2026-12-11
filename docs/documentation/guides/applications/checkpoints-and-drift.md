# Inspect drift and approve a generation baseline

The starter CLI stores generation evidence and workspace bookkeeping outside the project by default. A generation receipt, an undo journal and an approved checkpoint serve different purposes: current output ownership, reversible application, and an explicit comparison baseline.

For the runnable Todo example, use its wrapper to generate and inspect one artifact:

```bash
bun run example todo generate
bun run example todo why _generated/api/models/priority.py
```

The example runner exposes its ignored `.packs/` resources through a private Git index for its child commands. A raw `dryvx` command does not inherit that index, so the command forms below are for a regular project with pack resources visible to the Client, not a copy-and-paste Todo workflow.

Replace `<project>` with that project's root after trusting it and completing a successful generation with its configured actions and checks:

```text
bun run dryvx status --root <project>
```

`status` inspects freshness and drift; `why` explains an artifact from persisted evidence. Hand editing generated output can create drift. Fix its contract/template and regenerate rather than using that edit as another semantic input.

## Approve deliberately

A successful generation is not itself an approved checkpoint. After reviewing generated files and running their checks:

```text
bun run dryvx checkpoint approve --root <project>
bun run dryvx checkpoint status --root <project>
bun run dryvx explain change --baseline approved --root <project>
```

Approval requires matching successful generation inputs and bytes. Failed runs, dry runs, stale files and incomplete scopes cannot stand in for a valid baseline. Multi-application projects can specify a repeated `--app <activation>` selector; store checkpoints use `--store <name>`. Application and store selector kinds cannot be mixed in one checkpoint command.

To make checkpoint objects portable through version control, project configuration can explicitly opt in:

```yaml
checkpoints:
  storage: repository
```

Local storage remains the default. Review what the baseline contains before committing repository checkpoints; compression is not encryption. Checkpoints preserve approved evidence and do not implement database migrations or execute declared workflows.

## Undo and reset are different

`bun run dryvx undo --root <project>` uses the latest valid application journal, when available. It is not a general history restore or database rollback. Example `reset` deletes generated files, copied packs and local data; it is deliberately destructive and should not be presented as drift repair for a real project.

See [the starter CLI README](../../../../source/cli/README.md) for storage overrides and supported commands, and [troubleshooting](../operations/troubleshooting.md) before discarding unexpected output.

A successful generation receipt requires captured Runtime IR for every application source included in its checkpoint. An incomplete capture fails with `successful generation omitted Runtime IR source` before the receipt is updated. Existing approved checkpoints remain intact.
