import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import {
  readProjectClientSettings,
  safeToolingPath,
} from "#root/shared/project-config.js";
import { AGENTS_BEGIN, AGENTS_END, dryvReadme } from "./guides.ts";

export interface ProjectDocsResult {
  readonly written: readonly string[];
}
interface ProjectSourceGuide {
  readonly name: string;
  readonly type: string;
  readonly path: string;
  readonly entrypoint: string;
}
function sourceGuides(content: string): readonly ProjectSourceGuide[] {
  const raw: unknown = YAML.parse(content);
  if (!raw || typeof raw !== "object" || !("sources" in raw)) return [];
  const sources = raw.sources;
  if (!sources || typeof sources !== "object" || !("authoring" in sources))
    return [];
  const authoring = sources.authoring;
  if (!authoring || typeof authoring !== "object") return [];
  return Object.entries(authoring).flatMap(
    ([name, value]: [string, unknown]) => {
      if (
        !value ||
        typeof value !== "object" ||
        !("path" in value) ||
        typeof value.path !== "string" ||
        !("type" in value) ||
        typeof value.type !== "string"
      )
        return [];
      return [
        {
          name,
          type: value.type,
          path: value.path,
          entrypoint:
            "entrypoint" in value && typeof value.entrypoint === "string"
              ? value.entrypoint
              : "",
        },
      ];
    },
  );
}
function managed(existing: string | undefined, body: string): string {
  const block = `${AGENTS_BEGIN}\n${body.trim()}\n${AGENTS_END}`;
  if (!existing?.trim()) return `${block}\n`;
  const start = existing.indexOf(AGENTS_BEGIN);
  const end = existing.indexOf(AGENTS_END, start);
  if (start !== -1 && end > start)
    return (
      existing.slice(0, start) + block + existing.slice(end + AGENTS_END.length)
    );
  return `${existing.trimEnd()}\n\n${block}\n`;
}
/** Only this short discovery block belongs in the root agent file. */
export function mergeAgents(
  existing: string | undefined,
  workingPath = "dryv",
): string {
  return managed(
    existing,
    `## Dryv\n\nRead [the project Dryv guide](${workingPath}/README.md), [agent instructions](${workingPath}/AGENTS.md), and [the skills index](${workingPath}/agents/README.md) before changing Dryv inputs or generated output. Configuration lives in dryv.yaml. Official documentation: https://dryv.alidantech.org/docs.\n`,
  );
}
async function readIfExists(file: string): Promise<string | undefined> {
  try {
    return await readFile(file, "utf8");
  } catch (error) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return undefined;
    throw error;
  }
}
/** Refresh managed blocks; never replace authored project instructions or guides. */
export async function writeProjectDocs(
  root: string,
): Promise<ProjectDocsResult> {
  const settings = readProjectClientSettings(root);
  const working = settings.workspace.path;
  const source = await readIfExists(path.join(root, "dryv.yaml"));
  const sources = source === undefined ? [] : sourceGuides(source);
  const configLink = `${"../".repeat(working.split("/").length)}dryv.yaml`;
  const sourceTable = sources.length
    ? `\n## Configured authoring sources\n\n| Name | Type | Project-relative path | Entrypoint |\n| --- | --- | --- | --- |\n${sources.map((item) => `| ${item.name} | ${item.type} | ${item.path} | ${item.entrypoint || "—"} |`).join("\n")}\n`
    : "";
  const readme = dryvReadme()
    .replaceAll(".dryv/ir/", "DRYV_IR_PLACEHOLDER/")
    .replaceAll("dryv/", `${working}/`)
    .replaceAll("DRYV_IR_PLACEHOLDER/", `${working}/ir/`);
  const files: ReadonlyArray<readonly [string, string]> = [
    [
      `${working}/README.md`,
      `${readme}\n\n## Project configuration\n\n[Open dryv.yaml](${configLink}). Working folder: ${working}. Explicit source and destination paths are relative to dryv.yaml; changing workspace.path does not relocate files.\n\nservers.api connects CLI and editor clients. Optional servers.templates entries support explicit doctor/conformance workflows; they do not configure the Engine's renderer connections. Project ignore patterns control client workspace collection. Reusable argv declarations live in the top-level commands list; actions reference their IDs with commands: [id]. Lockfile and default IR/staging/repository checkpoint/migration paths follow workspace.path; machine caches and local state remain outside the project.\n\nSee [agent instructions](AGENTS.md), [skills](agents/README.md), and [official documentation](https://dryv.alidantech.org/docs).${sourceTable}`,
    ],
    [
      `${working}/AGENTS.md`,
      `# Dryv agent instructions\n\nRead [README.md](README.md), [the skills index](agents/README.md), and [project configuration](${configLink}). Repository-wide instructions still apply.\n\nCanonical Runtime IR is the semantic authority. Change authored inputs or packs and inspect a generation preview before applying output. Clients own filesystem and environment operations; Template Servers only analyze and render syntax. Preserve explicit source and destination paths.\n\nUse dryv validate, dryv plan, and dryv generate --dry-run to inspect changes. Use --json --no-input for automation. Trust author compilers and actions only within the user's authorized scope; never infer permission from this guide. See dryv docs errors for diagnostics.\n\nLoad the project, authoring, or pack skill only for the corresponding task. These are portable local resources linked here; they are not automatically installed into an AI tool.\n${sourceTable}`,
    ],
    [
      `${working}/agents/README.md`,
      `# Dryv agent resources\n\nStart with [the project guide](../README.md) and [agent instructions](../AGENTS.md).\n\n- [Project workflow](skills/dryv-project/SKILL.md): configuration, planning, generation, and diagnostics.\n- [Authoring](skills/dryv-authoring/SKILL.md): edit configured authoring sources and inspect canonical IR.\n- [Local packs](skills/dryv-packs/SKILL.md): edit pack templates and bindings.\n\nRead only the relevant skill. Use dryv docs for offline reference and [official documentation](https://dryv.alidantech.org/docs) for the full reference. Project-specific rules take precedence over these bundled guides.\n`,
    ],
  ];
  const written: string[] = [];
  for (const [relative, body] of files) {
    const target = safeToolingPath(root, relative);
    const previous = await readIfExists(target);
    await mkdir(path.dirname(target), { recursive: true });
    await writeFile(target, managed(previous, body), "utf8");
    written.push(relative);
  }
  const skills = [
    [
      "dryv-project",
      "Configure and operate this project's Dryv generation workflow, including planning and diagnostics.",
      "Read ../../../README.md and the root dryv.yaml. Use the declared sources, activations, destinations, and server connection. All explicit paths are project-relative. Preview changes with dryv plan and dryv generate --dry-run. Apply generation only within the requested scope. Use dryv why <path> for provenance, dryv doctor for setup, and dryv docs errors for diagnostics. Do not edit managed generated files to fix their inputs. Optional Template Server commands run only through explicit trusted launch workflows.",
    ],
    [
      "dryv-authoring",
      "Edit this project's Dryv authoring sources and inspect compiled canonical Runtime IR.",
      "Read ../../../README.md for configured authoring languages and source entrypoints. Edit the declared authoring sources rather than generated code. Authoring describes meaning; it must not select packs, output paths, or renderer syntax. Compile using dryv build, then inspect the configured IR destination and run dryv validate and dryv plan. Preserve independent authoring roots and explicit references. Read dryv docs authoring for language guidance; do not assume TypeScript when the configured source uses Python or IR.",
    ],
    [
      "dryv-packs",
      "Modify local Dryv packs, templates, capability bindings and generation output in this project.",
      "Read ../../../README.md and the packs configured in root dryv.yaml. Inspect the relevant dryv.pack.yaml, pack README, and tests before changing templates. Packs consume canonical IR projections; Template Servers own syntax analysis and rendering while the Engine decides output plans. Use explicit capability bindings and declared destinations. Validate the pack with dryv check <pack-path>, then preview project generation. Keep pack-specific .dryvignore behavior distinct from project ignore settings. Do not invent filesystem paths or hidden conventions.",
    ],
  ] as const;
  for (const [name, description, body] of skills) {
    const relative = `${working}/agents/skills/${name}/SKILL.md`;
    const target = safeToolingPath(root, relative);
    const previous = await readIfExists(target);
    // An existing unmarked skill belongs to its author.
    if (previous !== undefined && !previous.includes(AGENTS_BEGIN)) continue;
    const frontmatter = `---\nname: ${name}\ndescription: ${description}\n---\n\n`;
    await mkdir(path.dirname(target), { recursive: true });
    await writeFile(
      target,
      previous === undefined
        ? frontmatter + managed(undefined, `# ${name}\n\n${body}`)
        : managed(previous, `# ${name}\n\n${body}`),
      "utf8",
    );
    written.push(relative);
  }
  const agents = safeToolingPath(root, "AGENTS.md");
  await writeFile(
    agents,
    mergeAgents(await readIfExists(agents), working),
    "utf8",
  );
  written.push("AGENTS.md");
  return { written };
}
