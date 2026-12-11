import { lstat, readFile, realpath, stat } from "node:fs/promises";
import path from "node:path";
import {
  parseProjectClientText,
  safeToolingPath,
} from "#root/shared/project-config.js";

import { VirtualFile } from "#root/src/contracts/foundation.js";
import { normalizeDeclaredRelativePath } from "#root/src/resources/files.js";

const UTF8_DECODER = new TextDecoder("utf-8", { fatal: true });
const DEFAULT_ENTRYPOINT = "dryv.yaml";

export interface BootstrapLoadOptions {
  readonly entrypoint?: string;
  readonly maxFileBytes?: number;
}

export class BootstrapWorkspace {
  readonly root: string;
  readonly entrypoint: string;
  readonly files: readonly VirtualFile[];
  readonly byteLength: number;

  constructor(
    root: string,
    entrypoint: string,
    files: readonly VirtualFile[],
    byteLength: number,
  ) {
    this.root = root;
    this.entrypoint = entrypoint;
    this.files = Object.freeze([...files]);
    this.byteLength = byteLength;
    Object.freeze(this);
  }
}

function canonicalRelativePath(value: string, field: string): string {
  const canonical = normalizeDeclaredRelativePath(value, field).join("/");
  if (canonical !== value) throw new TypeError(`${field} must be canonical`);
  return canonical;
}

function isNodeError(error: unknown): error is NodeJS.ErrnoException {
  return error instanceof Error && "code" in error;
}

async function readBootstrapText(
  root: string,
  relative: string,
  maxFileBytes: number,
  required: boolean,
): Promise<VirtualFile | null> {
  const absolute = path.join(root, ...relative.split("/"));
  let fileStat: Awaited<ReturnType<typeof lstat>>;
  try {
    fileStat = await lstat(absolute);
  } catch (error: unknown) {
    if (!required && isNodeError(error) && error.code === "ENOENT") return null;
    if (required && isNodeError(error) && error.code === "ENOENT") {
      throw new TypeError(`Dryv bootstrap file not found: ${relative}`);
    }
    throw error;
  }

  if (fileStat.isSymbolicLink())
    throw new TypeError(
      `Dryv bootstrap file must not be a symlink: ${relative}`,
    );
  if (!fileStat.isFile())
    throw new TypeError(
      `Dryv bootstrap path is not a regular file: ${relative}`,
    );
  if (fileStat.size > maxFileBytes) {
    throw new TypeError(
      `Dryv bootstrap file exceeds ${maxFileBytes} bytes: ${relative}`,
    );
  }

  const bytes = await readFile(absolute);
  let content: string;
  try {
    content = UTF8_DECODER.decode(bytes);
  } catch {
    throw new TypeError(`Dryv bootstrap file must be UTF-8 text: ${relative}`);
  }
  return new VirtualFile(relative, content);
}

export async function loadBootstrapWorkspace(
  rootInput: string,
  options: BootstrapLoadOptions = {},
): Promise<BootstrapWorkspace> {
  const root = await realpath(path.resolve(rootInput));
  const rootStat = await stat(root);
  if (!rootStat.isDirectory())
    throw new TypeError(`workspace root is not a directory: ${rootInput}`);

  const entrypoint = canonicalRelativePath(
    options.entrypoint ?? DEFAULT_ENTRYPOINT,
    "Dryv entrypoint",
  );
  const maxFileBytes = options.maxFileBytes ?? 4 * 1024 * 1024;
  if (!Number.isSafeInteger(maxFileBytes) || maxFileBytes <= 0) {
    throw new TypeError(
      "max bootstrap file size must be a positive safe integer",
    );
  }

  const files: VirtualFile[] = [];
  let byteLength = 0;

  const entryFile = await readBootstrapText(
    root,
    entrypoint,
    maxFileBytes,
    true,
  );
  if (entryFile === null)
    throw new TypeError(`Dryv bootstrap file not found: ${entrypoint}`);
  files.push(entryFile);
  byteLength += Buffer.byteLength(entryFile.content, "utf8");

  const settings = parseProjectClientText(entryFile.content);
  safeToolingPath(root, settings.workspace.path);
  const lockPath = `${settings.workspace.path}/dryv.lock.yaml`;
  safeToolingPath(root, lockPath);
  if (entrypoint !== lockPath) {
    const lock = await readBootstrapText(root, lockPath, maxFileBytes, false);
    if (lock !== null) {
      files.push(lock);
      byteLength += Buffer.byteLength(lock.content, "utf8");
    }
  }

  files.sort((left, right) => {
    if (left.path === entrypoint) return -1;
    if (right.path === entrypoint) return 1;
    return left.path.localeCompare(right.path);
  });

  return new BootstrapWorkspace(root, entrypoint, files, byteLength);
}
