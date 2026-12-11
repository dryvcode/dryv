/** Built-in guides: the CLI documents itself, offline, for people and agents. */
export interface Guide {
  readonly topic: string;
  readonly title: string;
  readonly body: string;
}

const WORKFLOW = `# The Dryv loop

1. **Author** software meaning (schemas, operations, events) in TypeScript or Python.
2. **Configure** \`dryv.yaml\`: where the meaning lives, which packs run, where output goes.
3. **Check** with \`dryv validate\`, then \`dryv plan\` (writes nothing).
4. **Preview** with \`dryv generate --dry-run\`. Read the diff.
5. **Generate** with \`dryv generate\`. Dryv asks before writing.
6. **Understand** with \`dryv status\`, \`dryv why <path>\`, \`dryv explain change\`.
7. **Undo** with \`dryv undo\` if the last apply was wrong.

Rules of thumb:

- Never edit generated files marked as managed. Change the authored meaning or the pack instead.
- Files with \`.sf\` before the renderer extension are scaffolds: created once, then yours.
- In CI use \`dryv generate --check --json --no-input\`. It exits 2 when output is stale.
- If a command fails, the JSON \`code\` tells you why (\`dryv docs errors\`).
`;

const DRYV_YAML = `# dryv.yaml

\`dryv.yaml\` is the project contract. It never defines meaning; it connects meaning, packs and destinations.

\`\`\`yaml
version: dryv/v1alpha1
workspace:
  path: dryv                  # choose your project-relative tooling folder
servers:
  api: http://127.0.0.1:8750  # optional; this is the local default
ignore:
  - "private-data/"           # gitignore-style client collection patterns

sources:
  authoring:
    main: { type: typescript, path: dryv/contracts, entrypoint: index.ts }  # or type: python
  packs:
    local: { path: dryv/packs }

destinations:
  ir:
    compiled: { path: dryv/ir }
  models: { path: src/_gen/models }

authoring:
  source: { $ref: "#/sources/authoring/main" }
  destination: { $ref: "#/destinations/ir/compiled" }

packs:
  models:                                   # activation name: yours, one word or kebab-case
    source: { $ref: "#/sources/packs/local", path: models }
    destination: { $ref: "#/destinations/models" }
    # bind:                                  # fill the pack's "needs" with other activations
    #   schema.validation: { $ref: "#/packs/dtos" }

build:
  cache: reuse            # reuse | refresh | disabled
  default_action: generate  # plan | generate
\`\`\`

Conventions:

- Explicit paths remain relative to dryv.yaml; workspace.path controls init and tooling defaults without moving existing files.
- Project connections and ignores live here; separate project server/ignore files are unused.
- The lockfile is inside workspace.path. Machine-local caches and state remain external.

- Dryv keys are \`snake_case\`; fixed values are kebab-case or dot.case; names you invent are kebab-case.
- Reference things with \`$ref: "#/section/name"\`. A broken \`$ref\` is the most common mistake.
- Add packs with \`dryv pack add <id>\` rather than hand-writing sources. Find them with \`dryv pack search\`.
- Clean up generated code (unused imports, formatting) with actions: \`dryv action list\`, then \`dryv action add clean-imports-typescript\` (or \`-python\`).
- Reusable argv lives in the top-level \`commands\` list as \`{id, run}\`; actions reference IDs with \`commands: [id]\`. Actions choose \`stage: files\` or \`stage: final\`, and destinations select actions with \`$ref\`. Inline command definitions remain supported.
- Validate edits with \`dryv check dryv.yaml\`.
`;

const PACK_YAML = `# dryv.pack.yaml

A pack declares how canonical meaning becomes files. Scaffold one with \`dryv pack init <dir>\`.

A pack states:

- its **layout**: \`inject\` (default), \`package\` or \`project\`;
- which canonical subjects it **selects** and why;
- which **templates** run for each selection and what bounded context they get;
- which **artifacts** and symbols are planned, and where they go;
- what it **provides** and **needs** (capability slots such as \`schema.validation\`), bound in \`dryv.yaml\` with \`bind\`;
- renderer requirements (Jinja, Handlebars, Liquid or Mustache) and options.

Workflow while developing a pack:

\`\`\`bash
dryv pack inspect .     # what Dryv discovered: resources, ownership, renderers
dryv pack validate .    # manifest, filesystem and engine checks
dryv pack doctor .      # renderer and action readiness
dryv pack test .        # render against engine-owned sample IR in a temp dir
\`\`\`

Templates must not hide conventions: selection, context and paths all come from the manifest. Use \`dryv context\` to list the template context vocabulary.
`;

const AUTHORING = `# Authoring contracts

Describe software meaning once. Both authors compile to the same Runtime IR.

TypeScript (\`npm i -D @dryvcode/author @dryvcode/compiler\`):

\`\`\`ts
import { dryv, field, property, schema } from "@dryvcode/author";

const shop = dryv.group({ name: "shop" });
const values = shop.properties({
  Id: property.string.uuid(),
  Name: property.string(),
});
shop.schemas({ Product: schema({ id: field(values.Id).system(), name: field(values.Name) }) });

export default dryv.app({ name: "shop" }).groups(shop);
\`\`\`

Python (\`uv add --dev dryv-author dryv-compiler\`) uses the same concepts with Pythonic names.

Tips for correct contracts:

- Declare reusable **properties** first, then build **schemas** from them with \`field(...)\`.
- Mark generated fields with \`.system()\` so clients are not asked for them.
- Put related declarations in one **group**; export one \`dryv.app(...)\` as the default export.
- TypeScript runs unbundled on Node 22.18+ or Bun: use erasable syntax only (no \`enum\`, no \`namespace\`).
- Run \`dryv build\` to see compile errors and write the Runtime IR; \`dryv validate\` to check it against the engine.
`;

export const ERROR_CODES = [
  [
    "DRYV_INPUT_REQUIRED",
    "A value or approval is missing",
    "Pass the flag the message names, or `--yes` for a known change",
  ],
  [
    "DRYV_TRUST_REQUIRED",
    "Project code may not run yet",
    "Run `dryv trust` (never auto-granted in CI)",
  ],
  [
    "DRYV_CONFIGURATION_INVALID",
    "`dryv.yaml` is invalid",
    "Run `dryv check dryv.yaml`; look for broken `$ref`",
  ],
  ["DRYV_ARGUMENT_ERROR", "A flag is wrong", "See `dryv <command> --help`"],
  [
    "DRYV_PLAN_STALE",
    "The workspace changed since the plan",
    "Run `dryv plan` again",
  ],
  [
    "DRYV_UNDO_STALE",
    "Files changed since the last apply",
    "Undo is no longer safe; review with `dryv status`",
  ],
  [
    "DRYV_MANAGED_CONFLICT",
    "You edited a managed file the new output also changes",
    "Choose `--conflicts keep` or `overwrite`",
  ],
  [
    "DRYV_NOT_FOUND",
    "A path, pack or plan does not exist",
    "Check the name with `dryv pack list` or `dryv status`",
  ],
  [
    "DRYV_OPERATION_FAILED",
    "The operation failed",
    "Run `dryv doctor`, then retry with `-v`",
  ],
] as const;

const ERRORS = `# Errors and what to do

Use \`--json --no-input\` to get stable result codes.

| Code | Meaning | Fix |
| --- | --- | --- |
${ERROR_CODES.map(([code, meaning, fix]) => `| ${code} | ${meaning} | ${fix} |`).join("\n")}

First aid: \`dryv doctor\` checks the project, engine and pack catalogue. \`dryv info\` shows the engine in use (\`--api\` or \`DRYV_API_URL\`).
`;

const AGENTS = `# Working with Dryv as an agent

- Run commands with \`--json --no-input\`; branch on \`status\` and \`code\`.
- Order of operations: \`dryv doctor\` -> \`dryv validate\` -> \`dryv plan\` -> \`dryv generate --dry-run\` -> \`dryv generate --yes\`.
- Do not hand-edit managed generated files. Change \`dryv/contracts\`, \`dryv.yaml\` or the pack, then regenerate.
- Never choose names, structure or behaviour the user has not decided; ask.
- \`--yes\` approves a known change. It never resolves a managed-file conflict; pass \`--conflicts\` explicitly.
- Use \`dryv why <path>\` before touching a generated file and \`dryv explain change\` after generating.
- Discover packs with \`dryv pack search <query>\` and \`dryv pack info <id>\`; add with \`dryv pack add\`.
- Read the built-in guides: \`dryv docs\` lists them, \`dryv docs <topic>\` prints one.
`;

export const GUIDES: readonly Guide[] = [
  { topic: "workflow", title: "The Dryv loop", body: WORKFLOW },
  { topic: "dryv-yaml", title: "dryv.yaml", body: DRYV_YAML },
  {
    topic: "pack-yaml",
    title: "dryv.pack.yaml and pack development",
    body: PACK_YAML,
  },
  { topic: "authoring", title: "Authoring contracts", body: AUTHORING },
  { topic: "errors", title: "Errors and what to do", body: ERRORS },
  { topic: "agents", title: "Working with Dryv as an agent", body: AGENTS },
];

export function findGuide(topic: string): Guide | undefined {
  return GUIDES.find((guide) => guide.topic === topic);
}

export const AGENTS_BEGIN = "<!-- dryv:begin -->";
export const AGENTS_END = "<!-- dryv:end -->";

/** The block written into the project's AGENTS.md. Replaced in place on every sync. */
export function agentsBlock(): string {
  return `${AGENTS_BEGIN}
## Dryv

This project generates code with [Dryv](https://dryvcode.com). Read \`dryv/README.md\` first, or run \`dryv docs\`.

- Meaning lives in \`dryv/contracts\`; configuration in \`dryv.yaml\`. Do not hand-edit managed generated files.
- Loop: \`dryv validate\` -> \`dryv plan\` -> \`dryv generate --dry-run\` -> \`dryv generate\`.
- Use \`--json --no-input\` in scripts. On failure read the \`code\` and run \`dryv docs errors\`.
- Ask the user before choosing names, structure or behaviour.
${AGENTS_END}
`;
}

export function dryvReadme(): string {
  const topics = GUIDES.map(
    (g) => `- \`dryv docs ${g.topic}\`: ${g.title}`,
  ).join("\n");
  return `# Dryv in this project

Written by \`dryv init\`. Refresh it with \`dryv docs --write\`; this file is replaced when you do.

## Files

| File | Purpose |
| --- | --- |
| \`dryv.yaml\` | Project contract: sources, packs, destinations, build behaviour |
| \`dryv/contracts/\` | Authored software meaning (TypeScript or Python) |
| \`dryv/packs/\` | Local packs, if any |
| \`.dryv/ir/\` | Compiled Runtime IR (build output) |

## Daily loop

\`\`\`bash
dryv validate
dryv plan
dryv generate --dry-run
dryv generate
dryv why <generated-path>
\`\`\`

## Built-in guides

${topics}

${WORKFLOW.split("\n").slice(2).join("\n")}`;
}
