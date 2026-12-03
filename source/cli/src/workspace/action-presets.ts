import { readFile } from "node:fs/promises";
import YAML from "yaml";
import {
  type ConfigChange,
  objectField,
  readUsageDocument,
} from "./configure.ts";
import { stringifyUsageDocument } from "./usage-format.ts";

/** A ready-made project action: what to run on generated files so the output is clean. */
export interface ActionPreset {
  readonly id: string;
  readonly title: string;
  readonly description: string;
  readonly stage: "files" | "final";
  readonly extensions?: readonly string[];
  readonly run: readonly string[];
  /** What must be installed for the command to work. */
  readonly needs: string;
}

export const ACTION_PRESETS: readonly ActionPreset[] = [
  {
    id: "clean-imports-typescript",
    title: "Remove unused imports (TypeScript and JavaScript)",
    description:
      "Runs Biome's noUnusedImports rule with its fix on every generated .ts/.tsx/.js/.jsx file. Put your formatter action after it: removing a name can leave a stray comma.",
    stage: "files",
    extensions: [".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs"],
    run: [
      "npx",
      "--yes",
      "@biomejs/biome@2",
      "lint",
      "--write",
      "--unsafe",
      "--only=correctness/noUnusedImports",
      "$(files)",
    ],
    needs: "Node.js (npx downloads Biome)",
  },
  {
    id: "clean-imports-python",
    title: "Remove unused imports (Python)",
    description:
      "Runs Ruff's F401 fix on every generated .py file. Re-exports in __init__.py need __all__ or a noqa comment, or Ruff will treat them as unused.",
    stage: "files",
    extensions: [".py"],
    run: [
      "uvx",
      "ruff",
      "check",
      "--select",
      "F401",
      "--fix",
      "--quiet",
      "$(files)",
    ],
    needs: "uv (uvx runs Ruff)",
  },
  {
    id: "clean-imports-go",
    title: "Fix and sort imports (Go)",
    description:
      "Runs goimports on every generated .go file: it removes unused imports and adds missing ones.",
    stage: "files",
    extensions: [".go"],
    run: ["goimports", "-w", "$(files)"],
    needs: "goimports on the PATH",
  },
  {
    id: "clean-imports-dart",
    title: "Remove unused imports (Dart)",
    description:
      "Runs dart fix for the unused_import diagnostic over the destination after files are written.",
    stage: "final",
    run: ["dart", "fix", "--apply", "--code=unused_import"],
    needs: "the Dart SDK",
  },
];

export function findPreset(id: string): ActionPreset {
  const found = ACTION_PRESETS.find((preset) => preset.id === id);
  if (found === undefined) {
    throw new Error(
      `unknown action preset "${id}". Available: ${ACTION_PRESETS.map((p) => p.id).join(", ")}`,
    );
  }
  return found;
}

export interface AddActionOptions {
  readonly root: string;
  readonly preset: string;
  /** Destination keys to attach the action to. Empty means every code destination. */
  readonly destinations: readonly string[];
  /** The action id in dryv.yaml. Defaults to the preset id. */
  readonly name?: string;
}

interface DeclaredPresetCommand {
  readonly id: string;
  readonly run: readonly string[];
  readonly optional: boolean;
  readonly group: string | null;
}
function projectCommands(value: unknown): readonly DeclaredPresetCommand[] {
  if (value === undefined) return [];
  if (!Array.isArray(value)) throw new TypeError("commands must be a list");
  const ids = new Set<string>();
  return value.map((item: unknown): DeclaredPresetCommand => {
    if (
      item === null ||
      typeof item !== "object" ||
      !("id" in item) ||
      typeof item.id !== "string" ||
      !/^[a-z][a-z0-9-]*$/.test(item.id) ||
      !("run" in item) ||
      !Array.isArray(item.run) ||
      !item.run.length ||
      item.run.some((arg: unknown) => typeof arg !== "string")
    )
      throw new TypeError(
        "project commands require a valid id and non-empty argv array",
      );
    if (ids.has(item.id))
      throw new TypeError(`duplicate command ID ${item.id}`);
    ids.add(item.id);
    const optional = "optional" in item ? item.optional : false;
    const group = "group" in item ? item.group : null;
    if (
      typeof optional !== "boolean" ||
      (group !== null && typeof group !== "string")
    )
      throw new TypeError(`invalid command metadata for ${item.id}`);
    return { id: item.id, run: item.run as string[], optional, group };
  });
}

function codeDestinations(document: Record<string, unknown>): string[] {
  const destinations = document.destinations;
  if (typeof destinations !== "object" || destinations === null) return [];
  return Object.entries(destinations as Record<string, unknown>)
    .filter(
      ([key, value]) =>
        key !== "ir" &&
        typeof value === "object" &&
        value !== null &&
        typeof (value as Record<string, unknown>).path === "string",
    )
    .map(([key]) => key);
}

/**
 * Register the preset under `actions` and put it first in each destination's action list, so it runs
 * before formatters. Running it twice changes nothing.
 */
export async function planActionAdd(
  options: AddActionOptions,
): Promise<ConfigChange> {
  const preset = findPreset(options.preset);
  const { target, document } = await readUsageDocument(options.root);
  const id = options.name ?? preset.id;
  if (!/^[a-z][a-z0-9-]*$/.test(id))
    throw new Error("action names use lowercase letters, digits and dashes");

  const declared = projectCommands(document.commands);
  const existing = declared.find((command) => command.id === id);
  if (
    existing &&
    (JSON.stringify(existing.run) !== JSON.stringify(preset.run) ||
      existing.optional ||
      existing.group !== null)
  )
    throw new Error(
      `command ${id} already exists with a different definition; choose another --name`,
    );
  const yaml = YAML.parseDocument(await readFile(target, "utf8"));
  if (yaml.errors.length) throw yaml.errors[0];
  if (existing === undefined) {
    let commands = yaml.get("commands", true);
    if (commands === undefined) {
      yaml.set("commands", yaml.createNode([]));
      commands = yaml.get("commands", true);
    }
    if (!YAML.isSeq(commands)) throw new TypeError("commands must be a list");
    commands.add(yaml.createNode({ id, run: [...preset.run] }));
  }
  const actions = objectField(document, "actions");
  actions[id] = {
    stage: preset.stage,
    ...(preset.extensions ? { extensions: [...preset.extensions] } : {}),
    commands: [id],
  };

  const available = codeDestinations(document);
  const chosen =
    options.destinations.length > 0 ? options.destinations : available;
  if (chosen.length === 0)
    throw new Error(
      "dryv.yaml has no code destinations to attach the action to",
    );
  const destinations = objectField(document, "destinations");
  for (const key of chosen) {
    const destination = destinations[key];
    if (
      typeof destination !== "object" ||
      destination === null ||
      !available.includes(key)
    ) {
      throw new Error(
        `unknown destination "${key}". Code destinations: ${available.join(", ") || "none"}`,
      );
    }
    const record = destination as Record<string, unknown>;
    const list = Array.isArray(record.actions)
      ? [...(record.actions as unknown[])]
      : [];
    const ref = `#/actions/${id}`;
    const already = list.some(
      (entry) => (entry as { $ref?: string } | null)?.$ref === ref,
    );
    if (!already) list.unshift({ $ref: ref });
    record.actions = list;
    if (!already) yaml.setIn(["destinations", key, "actions"], list);
  }
  yaml.setIn(["actions", id], yaml.createNode(actions[id]));
  return { path: target, exists: true, content: stringifyUsageDocument(yaml) };
}
