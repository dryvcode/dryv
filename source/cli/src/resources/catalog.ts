import { readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";

import YAML from "yaml";

import { satisfiesVersion } from "#root/src/environment/local.js";

export const OFFICIAL_PACKS_REPOSITORY =
  "https://github.com/dryvcode/packs" as const;

interface PackSupport {
  readonly lifecycle?: "stable" | "preview" | "experimental" | "deprecated";
  readonly deprecation?: string;
  readonly replacement?: string;
  readonly engine?: string;
}

export interface PackCatalogEntry extends PackSupport {
  readonly id: string;
  readonly key: string;
  readonly title: string;
  readonly version: string;
  readonly summary: string;
  readonly description: string;
  readonly purpose: string;
  readonly languages: readonly string[];
  readonly frameworks: readonly string[];
  readonly tags: readonly string[];
  readonly provides?: readonly string[];
  readonly needs?: readonly string[];
  readonly status?: "active" | "retired";
  readonly repository: string;
  readonly root: string;
}

/**
 * Locate the packs checkout (the directory that holds `packs/<layout>/<purpose>/<pack>`):
 *   1. `DRYV_PACKS_REPO`, when set (explicit setting; an unusable value is an error, not skipped);
 *   2. the project root itself (when it is a packs checkout) or a sibling folder named `packs` next to it.
 * Parent directories are not searched, so an unrelated folder further up is never picked up, and the
 * current directory matters only as the default project root.
 */
export async function resolvePacksRepo(
  startDir: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<string> {
  const configured = env.DRYV_PACKS_REPO?.trim();
  if (configured !== undefined && configured !== "") {
    const explicit = path.resolve(configured);
    if (await hasCatalog(explicit)) return explicit;
    throw new Error(
      `DRYV_PACKS_REPO=${explicit} is not a packs checkout (expected packs/<layout>/<purpose>/<pack>/dryv.pack.yaml under it).`,
    );
  }
  const project = path.resolve(startDir);
  const tried = [project, path.join(path.dirname(project), "packs")];
  for (const candidate of tried)
    if (await hasCatalog(candidate)) return candidate;
  throw new Error(
    `No packs checkout found from ${path.resolve(startDir)}. Set DRYV_PACKS_REPO to a clone of the packs repository (a folder containing packs/<layout>/<purpose>/<pack>). Looked in: ${tried.join(", ")}`,
  );
}

async function hasCatalog(root: string): Promise<boolean> {
  try {
    return (await discoverPackIds(root)).length > 0;
  } catch {
    return false;
  }
}

async function exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

function stringArray(value: unknown): readonly string[] {
  if (!Array.isArray(value)) return Object.freeze([]);
  return Object.freeze(
    value.filter((item): item is string => typeof item === "string"),
  );
}

function stringValue(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

const versionPart = "(0|[1-9][0-9]{0,8})";
const engineClause = new RegExp(
  "^(>=|<=|==|=|>|<)?" +
    [versionPart, versionPart, versionPart].join("\\.") +
    "$",
);

function validEngineRange(value: string): boolean {
  // The earliest release allowed by all lower bounds must satisfy every clause.
  let earliest = "0.0.0";
  const base = 1_000_000_000;
  for (const clause of value.split(/ *, *| +/)) {
    const match = engineClause.exec(clause);
    if (!match) return false;
    const [, operator, major, minor, patch] = match;
    if (operator?.startsWith("<")) continue;
    const firstPatch = Number(patch) + Number(operator === ">");
    const firstMinor = Number(minor) + Number(firstPatch === base);
    const firstMajor = Number(major) + Number(firstMinor === base);
    if (firstMajor === base) return false;
    const candidate = [firstMajor, firstMinor % base, firstPatch % base].join(
      ".",
    );
    if (satisfiesVersion(candidate, `>${earliest}`)) earliest = candidate;
  }
  return satisfiesVersion(earliest, value);
}

function packSupport(id: string, info: Record<string, unknown>): PackSupport {
  const { lifecycle, deprecation, replacement, engine } = info;
  if (
    lifecycle !== undefined &&
    lifecycle !== "stable" &&
    lifecycle !== "preview" &&
    lifecycle !== "experimental" &&
    lifecycle !== "deprecated"
  )
    throw new Error(`${id}: invalid info.lifecycle`);
  if (
    lifecycle !== "deprecated" &&
    (deprecation !== undefined || replacement !== undefined)
  )
    throw new Error(
      `${id}: deprecation and replacement require lifecycle: deprecated`,
    );
  if (
    deprecation !== undefined &&
    (typeof deprecation !== "string" || !deprecation.trim())
  )
    throw new Error(`${id}: invalid info.deprecation`);
  if (
    replacement !== undefined &&
    (typeof replacement !== "string" ||
      !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(replacement))
  )
    throw new Error(`${id}: invalid info.replacement key`);
  if (
    engine !== undefined &&
    (typeof engine !== "string" || !validEngineRange(engine))
  )
    throw new Error(`${id}: invalid info.engine release range`);
  return {
    ...(lifecycle !== undefined && { lifecycle }),
    ...(deprecation !== undefined && { deprecation }),
    ...(replacement !== undefined && { replacement }),
    ...(engine !== undefined && { engine }),
  };
}

function checkReplacements(entries: readonly PackCatalogEntry[]): void {
  if (!entries.some((entry) => entry.replacement)) return;
  const byKey = new Map<string, PackCatalogEntry | null>();
  for (const entry of entries)
    byKey.set(entry.key, byKey.has(entry.key) ? null : entry);
  const checked = new Set<string>();
  for (const entry of entries) {
    const chain = new Set<string>();
    let current = entry;
    while (current.replacement && !checked.has(current.key)) {
      if (chain.has(current.key))
        throw new Error(`${entry.id}: circular replacement at ${current.key}`);
      chain.add(current.key);
      const next = byKey.get(current.replacement);
      if (next === null)
        throw new Error(
          `${current.id}: ambiguous replacement ${current.replacement}`,
        );
      if (!next)
        throw new Error(
          `${current.id}: missing replacement ${current.replacement}`,
        );
      current = next;
    }
    for (const key of chain) checked.add(key);
  }
}

async function discoverPackIds(root: string): Promise<readonly string[]> {
  const packsRoot = path.join(root, "packs");
  const found: string[] = [];
  for (const layout of await readdir(packsRoot, { withFileTypes: true })) {
    if (!layout.isDirectory()) continue;
    for (const purpose of await readdir(path.join(packsRoot, layout.name), {
      withFileTypes: true,
    })) {
      if (!purpose.isDirectory()) continue;
      for (const pack of await readdir(
        path.join(packsRoot, layout.name, purpose.name),
        { withFileTypes: true },
      )) {
        if (!pack.isDirectory()) continue;
        const id = `${layout.name}/${purpose.name}/${pack.name}`;
        if (await exists(path.join(packsRoot, id, "dryv.pack.yaml")))
          found.push(id);
      }
    }
  }
  return Object.freeze(found.sort());
}

export async function loadPackCatalog(
  root?: string,
  startDir: string = process.cwd(),
): Promise<readonly PackCatalogEntry[]> {
  root ??= await resolvePacksRepo(startDir);
  const ids = await discoverPackIds(root);
  const entries: PackCatalogEntry[] = [];
  for (const id of ids) {
    const manifestPath = path.join(root, "packs", id, "dryv.pack.yaml");
    const manifest = YAML.parse(await readFile(manifestPath, "utf8")) as Record<
      string,
      unknown
    >;
    const info =
      typeof manifest.info === "object" && manifest.info !== null
        ? (manifest.info as Record<string, unknown>)
        : {};
    entries.push({
      id,
      key: stringValue(manifest.key, id),
      title: stringValue(info.title, id),
      ...packSupport(id, info),
      version: stringValue(info.version, "0.0.0"),
      summary: stringValue(info.summary, stringValue(info.description)),
      description: stringValue(info.description),
      purpose: stringValue(info.purpose, id.split("/")[1] ?? ""),
      languages: stringArray(info.languages),
      frameworks: stringArray(info.frameworks),
      tags: stringArray(info.tags),
      repository: OFFICIAL_PACKS_REPOSITORY,
      root: "packs",
    });
  }
  checkReplacements(entries);
  return Object.freeze(
    entries.sort((left, right) => left.id.localeCompare(right.id)),
  );
}

export function searchPackCatalog(
  entries: readonly PackCatalogEntry[],
  query: string,
): readonly PackCatalogEntry[] {
  const normalized = query.trim().toLowerCase();
  if (normalized === "") return entries;
  const terms = normalized.split(/\s+/);
  return Object.freeze(
    entries.filter((entry) => {
      const haystack = [
        entry.id,
        entry.key,
        entry.title,
        entry.summary,
        entry.description,
        entry.purpose,
        ...entry.languages,
        ...entry.frameworks,
        ...entry.tags,
      ]
        .join(" ")
        .toLowerCase();
      return terms.every((term) => haystack.includes(term));
    }),
  );
}

export function catalogEntry(
  entries: readonly PackCatalogEntry[],
  idOrKey: string,
): PackCatalogEntry {
  const entry = entries.find(
    (item) => item.id === idOrKey || item.key === idOrKey,
  );
  if (entry === undefined) throw new Error(`unknown pack: ${idOrKey}`);
  return entry;
}
