import { mkdir, readFile, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import {
  parseProjectClientSettings,
  safeToolingPath,
} from "#root/shared/project-config.js";
import { validatePathInput } from "#root/src/cli/interaction.js";
import { stringifyUsageDocument } from "./usage-format.ts";

export type InitAuthor = "ir" | "typescript" | "python";
export type BuildDefaultAction = "plan" | "generate";
export type BuildCacheMode = "reuse" | "refresh" | "disabled";

export interface PackSelection {
  readonly key: string;
  readonly path: string;
}

export interface InitOptions {
  readonly root: string;
  readonly author: InitAuthor;
  readonly workspacePath?: string;
  readonly authorPath: string;
  readonly packSourcePath: string;
  readonly destination: string;
  readonly packs: readonly PackSelection[];
}

export interface ConfigureOptions {
  readonly root: string;
  readonly defaultAction?: BuildDefaultAction;
  readonly cache?: BuildCacheMode;
}

export interface AddPackOptions {
  readonly root: string;
  readonly activation: string;
  readonly packPath: string;
  readonly destination: string;
  readonly sourceName: string;
  readonly repository: string;
  /** Required when `dryv.yaml` has no such pack source yet; the catalogue pins no ref of its own. */
  readonly ref?: string;
  readonly sourceRoot: string;
}

export interface ConfigChange {
  readonly path: string;
  readonly exists: boolean;
  readonly content: string;
}

const USAGE_FILE = "dryv.yaml";

export async function usagePath(root: string): Promise<string> {
  return path.join(root, USAGE_FILE);
}

async function exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

function validateKey(value: string): string {
  if (!/^[a-z][a-z0-9-]*$/.test(value)) {
    throw new Error(`Dryv keys must be lower kebab-case: ${value}`);
  }
  return value;
}

function splitAuthorPath(value: string): {
  readonly path: string;
  readonly entrypoint: string;
} {
  const portable = validatePathInput(value, { portable: true });
  const separator = portable.lastIndexOf("/");
  if (separator < 0) {
    return { path: ".", entrypoint: portable };
  }
  return {
    path: portable.slice(0, separator),
    entrypoint: portable.slice(separator + 1),
  };
}

export function parsePackSelection(value: string): PackSelection {
  const separator = value.indexOf("=");
  const key =
    separator === -1
      ? path
          .basename(value)
          .replace(/[^A-Za-z0-9]+/g, "-")
          .toLowerCase()
      : value.slice(0, separator);
  const packPath = separator === -1 ? value : value.slice(separator + 1);
  return {
    key: validateKey(key),
    path: validatePathInput(packPath, { portable: true }),
  };
}

export function buildInitialUsage(options: InitOptions): string {
  const workspace = parseProjectClientSettings({
    workspace: { path: options.workspacePath ?? "dryv" },
  }).workspace;
  const packs =
    options.packs.length > 0
      ? options.packs
      : [{ key: "example", path: "example-pack" }];
  const destinations = Object.fromEntries(
    packs.map((pack) => [
      pack.key,
      { path: `${options.destination}/${pack.key}` },
    ]),
  );
  const authoring =
    options.author === "ir"
      ? {
          main: {
            type: "ir",
            path: validatePathInput(options.authorPath, { portable: true }),
          },
        }
      : {
          main: {
            type: options.author,
            ...splitAuthorPath(options.authorPath),
          },
        };
  const document = {
    version: "dryv/v1alpha1",
    workspace,
    ignore: [],
    sources: {
      authoring,
      packs: {
        local: {
          path: validatePathInput(options.packSourcePath, { portable: true }),
        },
      },
    },
    destinations: {
      ir: {
        main: { path: `${workspace.path}/ir` },
      },
      ...destinations,
    },
    authoring: {
      source: { $ref: "#/sources/authoring/main" },
      destination: { $ref: "#/destinations/ir/main" },
    },
    packs: Object.fromEntries(
      packs.map((pack) => [
        pack.key,
        {
          source: {
            $ref: "#/sources/packs/local",
            path: pack.path,
          },
          destination: { $ref: `#/destinations/${pack.key}` },
        },
      ]),
    ),
    build: {
      cache: "reuse",
      default_action: "generate",
    },
  };
  return stringifyUsageDocument(new YAML.Document(document));
}

export async function planInit(options: InitOptions): Promise<ConfigChange> {
  safeToolingPath(options.root, options.workspacePath ?? "dryv");
  const target = await usagePath(options.root);
  return {
    path: target,
    exists: await exists(target),
    content: buildInitialUsage(options),
  };
}

/** Preserve project rules while excluding this workspace's temporary file-action copies. */
export async function planStagingIgnore(
  root: string,
  workspace: string,
): Promise<ConfigChange | undefined> {
  const staging = `${workspace}/staging`;
  safeToolingPath(root, staging);
  const target = safeToolingPath(root, ".gitignore");
  let current = "";
  let present = false;
  try {
    current = await readFile(target, "utf8");
    present = true;
  } catch (error: unknown) {
    if (
      !(error instanceof Error) ||
      !("code" in error) ||
      error.code !== "ENOENT"
    )
      throw error;
  }
  // Escape Git pattern syntax so the rule names the configured directory literally.
  const rule = `/${staging.replace(/[\\*?[\]!# ]/g, "\\$&")}/`;
  if (current.split(/\r?\n/).some((line) => line === rule)) return undefined;
  const newline = current.includes("\r\n") ? "\r\n" : "\n";
  return {
    path: target,
    exists: present,
    content: `${current}${current === "" || current.endsWith("\n") ? "" : newline}${rule}${newline}`,
  };
}

export async function applyConfigChange(
  change: ConfigChange,
  force = false,
): Promise<void> {
  if (change.exists && !force)
    throw new Error(`${path.basename(change.path)} already exists`);
  await mkdir(path.dirname(change.path), { recursive: true });
  await writeFile(change.path, change.content, "utf8");
}

export async function planConfigure(
  options: ConfigureOptions,
): Promise<ConfigChange> {
  const target = await usagePath(options.root);
  if (!(await exists(target)))
    throw new Error("dryv.yaml does not exist; run dryv init first");
  const current = await readFile(target, "utf8");
  const document = YAML.parse(current) as Record<string, unknown> | null;
  if (document === null || typeof document !== "object")
    throw new Error("dryv.yaml must be a YAML object");
  const build =
    typeof document.build === "object" && document.build !== null
      ? (document.build as Record<string, unknown>)
      : {};
  if (options.defaultAction !== undefined)
    build.default_action = options.defaultAction;
  if (options.cache !== undefined) build.cache = options.cache;
  document.build = build;
  return {
    path: target,
    exists: true,
    content: stringifyUsageDocument(new YAML.Document(document)),
  };
}

export async function readUsageDocument(root: string): Promise<{
  readonly target: string;
  readonly document: Record<string, unknown>;
}> {
  const target = await usagePath(root);
  if (!(await exists(target)))
    throw new Error("dryv.yaml does not exist; run dryv init first");
  const current = await readFile(target, "utf8");
  const document = YAML.parse(current) as Record<string, unknown> | null;
  if (document === null || typeof document !== "object")
    throw new Error("dryv.yaml must be a YAML object");
  return { target, document };
}

export function objectField(
  document: Record<string, unknown>,
  key: string,
): Record<string, unknown> {
  const current = document[key];
  if (
    typeof current === "object" &&
    current !== null &&
    !Array.isArray(current)
  )
    return current as Record<string, unknown>;
  const created: Record<string, unknown> = {};
  document[key] = created;
  return created;
}

export async function planPackAdd(
  options: AddPackOptions,
): Promise<ConfigChange> {
  const { target, document } = await readUsageDocument(options.root);
  const sources = objectField(document, "sources");
  const packSources = objectField(sources, "packs");
  const sourceKey = validateKey(options.sourceName);
  const existingSource = packSources[sourceKey];
  if (existingSource === undefined) {
    if (options.ref === undefined || options.ref.trim() === "")
      throw new Error(
        `dryv.yaml has no pack source "${sourceKey}" yet: pass --ref <commit-or-tag> to pin the packs repository`,
      );
    packSources[sourceKey] = {
      repository: options.repository,
      ref: options.ref,
      root: validatePathInput(options.sourceRoot, { portable: true }),
    };
  } else if (
    typeof existingSource !== "object" ||
    existingSource === null ||
    Array.isArray(existingSource) ||
    !("repository" in existingSource) ||
    existingSource.repository !== options.repository
  ) {
    throw new Error(
      `pack source ${sourceKey} already exists with a different source; choose another source name`,
    );
  }
  // Adding an activation reuses its source's existing ref/root. Repinning is explicit in pack update.
  const destinations = objectField(document, "destinations");
  const packs = objectField(document, "packs");
  const activation = validateKey(options.activation);
  if (packs[activation] !== undefined || destinations[activation] !== undefined)
    throw new Error(
      `pack activation or destination ${activation} already exists`,
    );
  destinations[activation] = {
    path: validatePathInput(options.destination, { portable: true }),
  };
  packs[validateKey(options.activation)] = {
    source: {
      $ref: `#/sources/packs/${validateKey(options.sourceName)}`,
      path: validatePathInput(options.packPath, { portable: true }),
    },
    destination: { $ref: `#/destinations/${validateKey(options.activation)}` },
  };
  return {
    path: target,
    exists: true,
    content: stringifyUsageDocument(new YAML.Document(document)),
  };
}

export async function planPackRemove(
  root: string,
  activation: string,
): Promise<ConfigChange> {
  const { target, document } = await readUsageDocument(root);
  const key = validateKey(activation);
  const packs = objectField(document, "packs");
  delete packs[key];
  const destinations = objectField(document, "destinations");
  delete destinations[key];
  return {
    path: target,
    exists: true,
    content: stringifyUsageDocument(new YAML.Document(document)),
  };
}

export async function planPackUpdate(
  root: string,
  sourceName: string,
  ref: string,
): Promise<ConfigChange> {
  const { target, document } = await readUsageDocument(root);
  const sources = objectField(document, "sources");
  const packSources = objectField(sources, "packs");
  const source = packSources[validateKey(sourceName)];
  if (typeof source !== "object" || source === null || Array.isArray(source)) {
    throw new Error(`pack source not found: ${sourceName}`);
  }
  (source as Record<string, unknown>).ref = ref;
  return {
    path: target,
    exists: true,
    content: stringifyUsageDocument(new YAML.Document(document)),
  };
}
