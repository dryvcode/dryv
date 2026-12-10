# Engine conformance cases

Language-neutral cases that every Dryv Engine implementation must answer the same way. A case is a workspace
and the results the Engine must give for it. Nothing here depends on Python: another implementation reads
the same files and compares its answers with `expected.json`.

The cases pin behaviour before the Engine is made faster or ported. A change to speed, caching or transport
must leave every case unchanged.

## Layout

```text
cases/<id>/
├── case.json        written by hand: what to load
├── expected.json    generated: what the Engine must answer
└── input/           optional files that belong to this case only
```

`<id>` equals the folder name.

## `case.json`

```json
{
  "version": "dryv.conformance/v1alpha1",
  "id": "quickstart",
  "description": "What the case shows.",
  "entrypoint": "dryv.yaml",
  "mounts": [
    {
      "from": "repo:source/engine/python/engine/tests/fixtures/projects/quickstart",
      "to": "",
      "exclude": []
    }
  ]
}
```

- `entrypoint` is the project usage file inside the virtual workspace.
- Each mount copies files into the workspace. `from` starts with `repo:` (relative to the repository root) or
  `case:` (relative to the case folder) and names a folder or one file. `to` is the logical folder it lands in
  (`""` is the root). `exclude` lists patterns matched against the path relative to `from` (`*` also matches `/`).
- Mounts are applied in order and the first mount to provide a path wins, so a fixture can be listed before a
  shared fallback.
- Folders named `.git`, `.dryv`, `node_modules`, `generated` and `__pycache__` are skipped. Files that are not
  UTF-8 text are left out, because validation and planning do not read them.

## `expected.json`

Two results come from the same workspace.

| Key        | Operation                      | Fields                                                                                  |
| ---------- | ------------------------------ | --------------------------------------------------------------------------------------- |
| `validate` | validate the project           | `valid`, `diagnostics`                                                                  |
| `plan`     | plan the project, no rendering | `success`, `diagnostics`, `artifactCount`, `artifactPaths` (sorted), `digest` or `null` |

A diagnostic is `{ severity, code, source }`, sorted by code, then severity, then source. Messages are not
compared, so wording can improve without breaking a case.

`digest` is `sha256:` plus the hex digest of the planned artifacts exactly as the wire result carries them
(the `artifacts` array of the plan result, camelCase wire names), written as canonical JSON: keys sorted,
no spaces, UTF-8, no ASCII escaping. It is `null` when the plan fails.

## Running the cases

```bash
cd source/engine/python/engine
uv run pytest tests/conformance
```

To accept a deliberate change, rewrite `expected.json` from the current answer and review the diff:

```bash
DRYV_CONFORMANCE_UPDATE=1 uv run pytest tests/conformance
```

## The large opt-in case

`large-sokobeauty` replays a real project of about 7200 planned artifacts, too big to keep in the repository, so its
`expected.json` holds digests only (`artifactCount`, `digest`, and `pathsDigest` over the sorted paths, with
`artifactPaths` empty). `case.json` names an environment variable instead of mounts:

```json
{ "external_project_env": "DRYV_CONFORMANCE_LARGE_PROJECT" }
```

The test is skipped unless that variable points at a folder holding `project.json`: the exact project an Engine
received, written by the API when it runs with `DRYV_API_DUMP_PROJECT=<folder>` (a developer aid; any real
`generate` writes it, built Runtime IR and materialized packs included):

```bash
DRYV_API_DUMP_PROJECT=/tmp/large bun run dev:engine           # then run any generate against the project
DRYV_CONFORMANCE_LARGE_PROJECT=/tmp/large uv run pytest tests/conformance -k large
```

The digests were taken from the SokoBeauty project at the time of the case; they change when its contracts or
packs change, so refresh them with `DRYV_CONFORMANCE_UPDATE=1` when that is intended.

## What the cases do not cover yet

- Rendered content. Cases stop at the plan because rendering needs Template Servers; pack tests under
  `examples/packs/*/tests` cover rendered output of the public packs.
- Projects authored in TypeScript or Python (`core-journey`) and projects that need a preparation step
  (`nestjs-execution`). They need a compiled IR first.
