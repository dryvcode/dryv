import { execFile } from "node:child_process";
import { lstat, readdir, readFile, realpath, stat } from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";
import ignore, { type Ignore } from "ignore";
import YAML from "yaml";
import {
  readProjectClientSettings,
  workspacePath,
} from "#root/shared/project-config.js";
import { VirtualFile } from "#root/src/contracts/foundation.js";
import { loadBootstrapWorkspace } from "./bootstrap.ts";

const execFileAsync = promisify(execFile);
const REPLACEMENT_CHARACTER = "\uFFFD";

export type WorkspaceSource = "git" | "filesystem";

export class WorkspaceSnapshot {
  readonly root: string;
  readonly files: readonly VirtualFile[];
  readonly source: WorkspaceSource;
  readonly skipped: readonly string[];
  readonly byteLength: number;

  constructor(
    root: string,
    files: readonly VirtualFile[],
    source: WorkspaceSource,
    skipped: readonly string[],
    byteLength: number,
  ) {
    this.root = root;
    this.files = Object.freeze([...files]);
    this.source = source;
    this.skipped = Object.freeze([...skipped]);
    this.byteLength = byteLength;
    Object.freeze(this);
  }
}

export interface WorkspaceLoadOptions {
  readonly maxFileBytes?: number;
  readonly extraIgnores?: readonly string[];
}

function portablePath(root: string, absolute: string): string {
  return path.relative(root, absolute).split(path.sep).join("/");
}

async function gitFileList(root: string): Promise<string[] | null> {
  try {
    const { stdout } = await execFileAsync(
      "git",
      ["ls-files", "-z", "--cached", "--others", "--exclude-standard"],
      { cwd: root, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
    );
    return stdout.split("\0").filter(Boolean);
  } catch {
    return null;
  }
}

/** The parts of dryv.yaml naming local packs and IR files; the Engine validates the rest. */
interface DeclaredPaths {
  readonly path?: unknown;
  readonly type?: unknown;
}
interface DeclaredSources {
  readonly sources?: {
    readonly authoring?: Readonly<Record<string, DeclaredPaths>>;
    readonly packs?: Readonly<Record<string, DeclaredPaths>>;
  };
}

interface DeclaredPath {
  readonly path: string;
  readonly file: boolean;
}

async function declaredPaths(root: string): Promise<DeclaredPath[]> {
  const sources = (
    YAML.parse(
      await readIgnoreFile(root, "dryv.yaml"),
    ) as DeclaredSources | null
  )?.sources;
  return [
    ...Object.values(sources?.packs ?? {}).map((source) => ({
      source,
      file: false,
    })),
    ...Object.values(sources?.authoring ?? {})
      .filter((source) => source.type === "ir")
      .map((source) => ({ source, file: true })),
  ].flatMap(({ source, file }) => {
    try {
      return [{ path: workspacePath(source.path ?? ""), file }];
    } catch {
      return [];
    }
  });
}

/**
 * A repository lists a submodule only as its gitlink. Declared local packs and IR
 * files inside one are listed by Git from their own directory.
 */
async function submoduleFiles(
  root: string,
  listed: readonly string[],
): Promise<string[]> {
  const found: string[] = [];
  for (const declared of await declaredPaths(root)) {
    if (
      listed.some((file) =>
        declared.file
          ? file === declared.path
          : file.startsWith(`${declared.path}/`),
      )
    )
      continue;
    const parent = declared.file
      ? path.posix.dirname(declared.path)
      : declared.path;
    const directory = path.join(root, ...parent.split("/"));
    let resolved: string;
    try {
      resolved = await realpath(directory);
    } catch (error: unknown) {
      if (isNodeError(error) && error.code === "ENOENT") continue;
      throw error;
    }
    if (resolved !== directory) continue;
    for (const name of (await gitFileList(directory)) ?? []) {
      const file = path.posix.join(parent, name);
      if (!declared.file || file === declared.path) found.push(file);
    }
  }
  return found;
}

async function walkFiles(
  root: string,
  matcher: Awaited<ReturnType<typeof createIgnoreMatcher>>,
): Promise<string[]> {
  const found: string[] = [];

  async function walk(directory: string): Promise<void> {
    const entries = await readdir(directory, { withFileTypes: true });
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      const absolute = path.join(directory, entry.name);
      const relative = portablePath(root, absolute);
      const candidate = entry.isDirectory() ? `${relative}/` : relative;
      if (matcher.ignores(candidate)) continue;
      if (entry.isSymbolicLink()) continue;
      if (entry.isDirectory()) await walk(absolute);
      else if (entry.isFile()) found.push(relative);
    }
  }

  await walk(root);
  return found;
}

function looksBinary(buffer: Buffer): boolean {
  const sample = buffer.subarray(0, Math.min(buffer.length, 8192));
  return sample.includes(0);
}

function isNodeError(error: unknown): error is NodeJS.ErrnoException {
  return error instanceof Error && "code" in error;
}

const DEFAULT_IGNORES = [
  ".git/",
  "node_modules/",
  ".dryv/.cache/",
  ".dryv/contracts/",
  ".dryv/state/",
  ".dryv/plans/",
  ".dryv/journal/",
  ".dryv/logs/",
] as const;

async function readIgnoreFile(root: string, name: string): Promise<string> {
  try {
    return await readFile(path.join(root, name), "utf8");
  } catch (error: unknown) {
    if (isNodeError(error) && error.code === "ENOENT") return "";
    throw error;
  }
}

async function createIgnoreMatcher(
  root: string,
  extraPatterns: readonly string[] = [],
  includeGitIgnore = true,
): Promise<Ignore> {
  const matcher = ignore();
  matcher.add(DEFAULT_IGNORES);
  if (includeGitIgnore) {
    const gitIgnore = await readIgnoreFile(root, ".gitignore");
    if (gitIgnore) matcher.add(gitIgnore);
  }
  const settings = readProjectClientSettings(root);
  matcher.add(`${settings.workspace.path}/staging/`);
  matcher.add([...settings.ignore]);
  if (extraPatterns.length > 0) matcher.add([...extraPatterns]);
  return matcher;
}

export async function loadWorkspace(
  rootInput: string,
  options: WorkspaceLoadOptions = {},
): Promise<WorkspaceSnapshot> {
  const maxFileBytes = options.maxFileBytes ?? 5 * 1024 * 1024;
  const extraIgnores = options.extraIgnores ?? [];
  const root = await realpath(path.resolve(rootInput));
  const rootStat = await stat(root);
  if (!rootStat.isDirectory())
    throw new TypeError(`workspace root is not a directory: ${root}`);

  const gitFiles = await gitFileList(root);
  const matcher = await createIgnoreMatcher(
    root,
    extraIgnores,
    gitFiles === null,
  );
  const source: WorkspaceSource = gitFiles === null ? "filesystem" : "git";
  const candidates =
    gitFiles === null
      ? await walkFiles(root, matcher)
      : [...gitFiles, ...(await submoduleFiles(root, gitFiles))];
  const uniqueCandidates = [...new Set(candidates)].sort();
  const files: VirtualFile[] = [];
  const skipped: string[] = [];
  let byteLength = 0;

  for (const relative of uniqueCandidates) {
    if (matcher.ignores(relative)) continue;
    const absolute = path.join(root, ...relative.split("/"));
    let fileStat: Awaited<ReturnType<typeof lstat>>;
    try {
      fileStat = await lstat(absolute);
    } catch (error: unknown) {
      if (isNodeError(error) && error.code === "ENOENT") continue;
      throw error;
    }
    if (!fileStat.isFile() || fileStat.isSymbolicLink()) {
      skipped.push(`${relative} (not a regular file)`);
      continue;
    }
    if (fileStat.size > maxFileBytes) {
      skipped.push(`${relative} (${fileStat.size} bytes exceeds limit)`);
      continue;
    }
    const buffer = await readFile(absolute);
    if (looksBinary(buffer)) {
      skipped.push(`${relative} (binary)`);
      continue;
    }
    const content = buffer.toString("utf8");
    if (content.includes(REPLACEMENT_CHARACTER)) {
      skipped.push(`${relative} (not valid UTF-8 text)`);
      continue;
    }
    files.push(new VirtualFile(relative, content));
    byteLength += buffer.length;
  }

  return new WorkspaceSnapshot(root, files, source, skipped, byteLength);
}

export async function loadDryvWorkspace(
  rootInput: string,
  options: WorkspaceLoadOptions = {},
): Promise<WorkspaceSnapshot> {
  const bootstrap = await loadBootstrapWorkspace(rootInput);
  const snapshot = await loadWorkspace(bootstrap.root, options);

  if (!snapshot.files.some((file) => file.path === bootstrap.entrypoint)) {
    throw new TypeError(
      `Dryv project entrypoint was excluded from workspace upload: ${bootstrap.entrypoint}`,
    );
  }

  return snapshot;
}
