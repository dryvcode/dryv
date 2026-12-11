import { createHash } from "node:crypto";
import { type Dirent, realpathSync } from "node:fs";
import {
  mkdir,
  readdir,
  readFile,
  rename,
  rm,
  stat,
  utimes,
  writeFile,
} from "node:fs/promises";
import os from "node:os";
import path from "node:path";

/**
 * Dryv keeps its own bookkeeping (plans, journals, receipts, logs, git cache)
 * outside the user's project, in per-user directories:
 *
 * - cache  (safe to delete, re-created on demand): git pack clones
 * - state  (per project): last-applied receipt, saved plans, journals, logs
 *
 * `DRYV_HOME` forces both under one root (`$DRYV_HOME/cache`, `$DRYV_HOME/state`).
 * `DRYV_STATE_HOME` overrides state independently, including workspace trust.
 */

export const STORAGE_POLICY = Object.freeze({
  runs: 5,
  plans: 5,
  journals: 5,
  logs: 10,
  maxAgeDays: 14,
  maxProjectBytes: 256 * 1024 * 1024,
  gitCacheMaxAgeDays: 45,
  /** Legacy in-project folders that Dryv no longer writes. */
  legacyProjectEntries: Object.freeze([
    "state",
    "plans",
    "journal",
    "logs",
    ".cache",
  ]),
});

export interface StorageRoots {
  readonly cache: string;
  readonly state: string;
}

export function resolveStorageRoots(
  env: NodeJS.ProcessEnv = process.env,
  platform: NodeJS.Platform = process.platform,
  home: string = os.homedir(),
): StorageRoots {
  const override = env.DRYV_HOME?.trim();
  const stateOverride = env.DRYV_STATE_HOME?.trim();
  let roots: StorageRoots;
  if (override) {
    const base = path.resolve(override);
    roots = {
      cache: path.join(base, "cache"),
      state: path.join(base, "state"),
    };
  } else if (platform === "win32") {
    const local =
      env.LOCALAPPDATA?.trim() || path.join(home, "AppData", "Local");
    roots = {
      cache: path.join(local, "dryvx", "Cache"),
      state: path.join(local, "dryvx", "State"),
    };
  } else if (platform === "darwin") {
    roots = {
      cache: path.join(home, "Library", "Caches", "dryvx"),
      state: path.join(home, "Library", "Application Support", "dryvx"),
    };
  } else {
    roots = {
      cache: path.join(
        env.XDG_CACHE_HOME?.trim() || path.join(home, ".cache"),
        "dryvx",
      ),
      state: path.join(
        env.XDG_STATE_HOME?.trim() || path.join(home, ".local", "state"),
        "dryvx",
      ),
    };
  }
  return {
    cache: path.resolve(roots.cache),
    state: path.resolve(stateOverride || roots.state),
  };
}

export function gitCacheRoot(): string {
  return path.join(resolveStorageRoots().cache, "git");
}

function canonicalRoot(root: string): string {
  try {
    return realpathSync(root);
  } catch {
    return path.resolve(root);
  }
}

export function projectKey(root: string): string {
  const canonical = canonicalRoot(root);
  const slug =
    path
      .basename(canonical)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "project";
  const hash = createHash("sha256")
    .update(canonical)
    .digest("hex")
    .slice(0, 12);
  return `${slug.slice(0, 40)}-${hash}`;
}

export function projectStateRoot(root: string): string {
  return path.join(resolveStorageRoots().state, "projects", projectKey(root));
}

export function projectStatePath(root: string, ...segments: string[]): string {
  return path.join(projectStateRoot(root), ...segments);
}

interface ProjectMarker {
  readonly root: string;
  readonly lastUsedAt: string;
}

const PROJECT_MARKER = "project.json";

/** Records which project owns this state folder, so orphans can be found. */
export async function touchProjectState(root: string): Promise<void> {
  const directory = projectStateRoot(root);
  await mkdir(directory, { recursive: true });
  const marker: ProjectMarker = {
    root: canonicalRoot(root),
    lastUsedAt: new Date().toISOString(),
  };
  const target = path.join(directory, PROJECT_MARKER);
  const temporary = `${target}.${process.pid}.tmp`;
  await writeFile(temporary, `${JSON.stringify(marker, null, 2)}\n`);
  await rename(temporary, target);
}

export async function touchPath(target: string): Promise<void> {
  const now = new Date();
  try {
    await utimes(target, now, now);
  } catch {
    // Best effort: the entry may have been removed concurrently.
  }
}

export async function directoryBytes(target: string): Promise<number> {
  let total = 0;
  let entries: Dirent[];
  try {
    entries = await readdir(target, { withFileTypes: true });
  } catch {
    return 0;
  }
  for (const entry of entries) {
    const child = path.join(target, entry.name);
    if (entry.isDirectory()) total += await directoryBytes(child);
    else if (entry.isFile()) {
      try {
        total += (await stat(child)).size;
      } catch {
        // Removed while scanning.
      }
    }
  }
  return total;
}

export interface CleanedEntry {
  readonly path: string;
  readonly bytes: number;
  readonly reason: string;
}

export interface CleanReport {
  readonly dryRun: boolean;
  readonly entries: readonly CleanedEntry[];
  readonly bytes: number;
}

export interface CleanOptions {
  /** Limit cleaning to one project; omitted means every known project and the cache. */
  readonly root?: string;
  readonly dryRun?: boolean;
  /** Remove everything Dryv stored for the scope, keeping nothing. */
  readonly all?: boolean;
}

const DAY_MS = 24 * 60 * 60 * 1000;

interface Candidate {
  readonly path: string;
  readonly name: string;
  readonly mtimeMs: number;
  readonly bytes: number;
}

async function listCandidates(directory: string): Promise<Candidate[]> {
  let entries: Dirent[];
  try {
    entries = await readdir(directory, { withFileTypes: true });
  } catch {
    return [];
  }
  const result: Candidate[] = [];
  for (const entry of entries) {
    const full = path.join(directory, entry.name);
    try {
      const info = await stat(full);
      result.push({
        path: full,
        name: entry.name,
        mtimeMs: info.mtimeMs,
        bytes: entry.isDirectory() ? await directoryBytes(full) : info.size,
      });
    } catch {
      // Removed while scanning.
    }
  }
  return result.sort((a, b) => b.mtimeMs - a.mtimeMs);
}

async function collectProjectEntries(
  stateRoot: string,
  all: boolean,
  now: number,
): Promise<CleanedEntry[]> {
  const doomed: CleanedEntry[] = [];
  const groups: ReadonlyArray<readonly [string, number]> = [
    ["state/runs", STORAGE_POLICY.runs],
    ["plans", STORAGE_POLICY.plans],
    ["journal", STORAGE_POLICY.journals],
    ["logs", STORAGE_POLICY.logs],
  ];
  const kept: Candidate[] = [];
  for (const [relative, limit] of groups) {
    const candidates = await listCandidates(path.join(stateRoot, relative));
    candidates.forEach((candidate, index) => {
      const tooMany = index >= limit;
      const tooOld =
        index > 0 &&
        now - candidate.mtimeMs > STORAGE_POLICY.maxAgeDays * DAY_MS;
      if (all || tooMany || tooOld) {
        doomed.push({
          path: candidate.path,
          bytes: candidate.bytes,
          reason: all ? "clean --all" : tooMany ? "over retention" : "expired",
        });
      } else if (index > 0) kept.push(candidate);
    });
  }
  if (!all) {
    let total = await directoryBytes(stateRoot);
    total -= doomed.reduce((sum, item) => sum + item.bytes, 0);
    // Evict oldest non-latest entries until under the size cap.
    for (const candidate of kept.sort((a, b) => a.mtimeMs - b.mtimeMs)) {
      if (total <= STORAGE_POLICY.maxProjectBytes) break;
      doomed.push({
        path: candidate.path,
        bytes: candidate.bytes,
        reason: "over size cap",
      });
      total -= candidate.bytes;
    }
  }
  return doomed;
}

async function readMarker(directory: string): Promise<ProjectMarker | null> {
  try {
    const value: unknown = JSON.parse(
      await readFile(path.join(directory, PROJECT_MARKER), "utf8"),
    );
    if (
      typeof value === "object" &&
      value !== null &&
      "root" in value &&
      typeof value.root === "string"
    )
      return { root: value.root, lastUsedAt: "" };
  } catch {
    // Missing or unreadable marker: treated as unknown ownership.
  }
  return null;
}

async function exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

export async function cleanStorage(
  options: CleanOptions = {},
): Promise<CleanReport> {
  const now = Date.now();
  const all = options.all === true;
  const dryRun = options.dryRun === true;
  const roots = resolveStorageRoots();
  const doomed: CleanedEntry[] = [];

  if (options.root !== undefined) {
    const stateRoot = projectStateRoot(options.root);
    doomed.push(...(await collectProjectEntries(stateRoot, all, now)));
    if (all) {
      doomed.push({
        path: stateRoot,
        bytes: await directoryBytes(stateRoot),
        reason: "clean --all",
      });
    }
    const projectDir = path.join(canonicalRoot(options.root), ".dryv");
    for (const name of STORAGE_POLICY.legacyProjectEntries) {
      const legacy = path.join(projectDir, name);
      if (await exists(legacy))
        doomed.push({
          path: legacy,
          bytes: await directoryBytes(legacy),
          reason: "legacy in-project storage",
        });
    }
  } else {
    for (const project of await listCandidates(
      path.join(roots.state, "projects"),
    )) {
      const marker = await readMarker(project.path);
      const orphan = marker !== null && !(await exists(marker.root));
      if (all || orphan) {
        doomed.push({
          path: project.path,
          bytes: project.bytes,
          reason: all ? "clean --all" : "project folder no longer exists",
        });
      } else {
        doomed.push(...(await collectProjectEntries(project.path, false, now)));
      }
    }
    for (const kind of ["repositories", "checkouts"]) {
      for (const repo of await listCandidates(
        path.join(roots.cache, "git", kind),
      )) {
        const expired =
          now - repo.mtimeMs > STORAGE_POLICY.gitCacheMaxAgeDays * DAY_MS;
        if (all || expired)
          doomed.push({
            path: repo.path,
            bytes: repo.bytes,
            reason: all ? "clean --all" : "unused git cache",
          });
      }
    }
  }

  // Parents may already be doomed (e.g. whole project folder); drop nested entries.
  const unique = doomed.filter(
    (item) =>
      !doomed.some(
        (other) =>
          other !== item && item.path.startsWith(`${other.path}${path.sep}`),
      ),
  );
  if (!dryRun)
    for (const item of unique)
      await rm(item.path, { recursive: true, force: true });
  return {
    dryRun,
    entries: unique,
    bytes: unique.reduce((sum, item) => sum + item.bytes, 0),
  };
}

/**
 * Cheap self-cleaning run after Dryv writes state: applies retention, age and
 * size limits for one project and removes legacy in-project storage.
 */
export async function autoCleanProject(root: string): Promise<void> {
  try {
    await cleanStorage({ root });
  } catch {
    // Housekeeping must never fail a generation run.
  }
}
