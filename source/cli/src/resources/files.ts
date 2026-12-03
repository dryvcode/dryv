import { createHash } from "node:crypto";
import { lstat, readdir, readFile, realpath, stat } from "node:fs/promises";
import path from "node:path";

import {
  BinaryResourceFile,
  type ResourceFile,
  TextResourceFile,
} from "./contracts.ts";

const UTF8_DECODER = new TextDecoder("utf-8", { fatal: true });
const EXCLUDED_ROOT_NAMES = new Set([".git", ".dryv", "node_modules"]);

export interface ResourceLimits {
  readonly maxFiles?: number;
  readonly maxFileBytes?: number;
  readonly maxTotalBytes?: number;
}

export interface ResourceCollectionOptions {
  readonly requirePackManifest?: boolean;
}

export interface CollectedResourceDirectory {
  readonly root: string;
  readonly files: readonly ResourceFile[];
  readonly contentDigest: string;
  readonly byteLength: number;
}

function digestBytes(bytes: Uint8Array): string {
  return `sha256:${createHash("sha256").update(bytes).digest("hex")}`;
}

export function normalizeDeclaredRelativePath(
  value: string,
  field: string,
): readonly string[] {
  if (!value.trim()) throw new TypeError(`${field} must not be empty`);
  if (value.includes("\0"))
    throw new TypeError(`${field} must not contain NUL`);
  if (value.includes("\\"))
    throw new TypeError(`${field} must use '/' separators`);
  if (path.posix.isAbsolute(value) || /^[A-Za-z]:/.test(value)) {
    throw new TypeError(`${field} must be project-relative`);
  }

  const parts = value.split("/").filter((part) => part !== "" && part !== ".");
  if (parts.some((part) => part === "..")) {
    throw new TypeError(`${field} must not escape its root`);
  }
  return parts;
}

export function resolveDeclaredPath(
  root: string,
  value: string,
  field: string,
): string {
  const parts = normalizeDeclaredRelativePath(value, field);
  return path.join(root, ...parts);
}

function resourcePath(root: string, absolute: string): string {
  return path.relative(root, absolute).split(path.sep).join("/");
}

function shouldExclude(relative: string): boolean {
  const first = relative.split("/", 1)[0];
  return first !== undefined && EXCLUDED_ROOT_NAMES.has(first);
}

function digestFiles(files: readonly ResourceFile[]): string {
  const digest = createHash("sha256");
  digest.update("dryv.resource/v1\0", "utf8");
  for (const file of files) {
    digest.update(file.path, "utf8");
    digest.update("\0", "utf8");
    digest.update(file.sha256, "utf8");
    digest.update("\n", "utf8");
  }
  return `sha256:${digest.digest("hex")}`;
}

function parseFile(relative: string, buffer: Buffer): ResourceFile {
  const sha256 = digestBytes(buffer);
  try {
    return new TextResourceFile(
      relative,
      UTF8_DECODER.decode(buffer),
      sha256,
      buffer.length,
    );
  } catch {
    return new BinaryResourceFile(relative, buffer, sha256, buffer.length);
  }
}

export async function collectResourceDirectory(
  rootInput: string,
  limits: ResourceLimits = {},
  options: ResourceCollectionOptions = {},
): Promise<CollectedResourceDirectory> {
  const maxFiles = limits.maxFiles ?? 10_000;
  const maxFileBytes = limits.maxFileBytes ?? 32 * 1024 * 1024;
  const maxTotalBytes = limits.maxTotalBytes ?? 256 * 1024 * 1024;
  const root = await realpath(rootInput);
  const rootStat = await stat(root);
  if (!rootStat.isDirectory())
    throw new TypeError(`resource root is not a directory: ${rootInput}`);

  const files: ResourceFile[] = [];
  let byteLength = 0;

  async function walk(directory: string): Promise<void> {
    const entries = await readdir(directory, { withFileTypes: true });
    entries.sort((left, right) => left.name.localeCompare(right.name));

    for (const entry of entries) {
      const absolute = path.join(directory, entry.name);
      const relative = resourcePath(root, absolute);
      if (shouldExclude(relative)) continue;

      const entryStat = await lstat(absolute);
      if (entryStat.isSymbolicLink()) {
        throw new TypeError(`resource contains a symbolic link: ${relative}`);
      }
      if (entryStat.isDirectory()) {
        await walk(absolute);
        continue;
      }
      if (!entryStat.isFile()) {
        throw new TypeError(
          `resource contains a non-regular file: ${relative}`,
        );
      }
      if (entryStat.size > maxFileBytes) {
        throw new TypeError(
          `resource file exceeds ${maxFileBytes} bytes: ${relative}`,
        );
      }
      if (files.length >= maxFiles) {
        throw new TypeError(`resource exceeds the ${maxFiles} file limit`);
      }

      const buffer = await readFile(absolute);
      byteLength += buffer.length;
      if (byteLength > maxTotalBytes) {
        throw new TypeError(`resource exceeds the ${maxTotalBytes} byte limit`);
      }
      files.push(parseFile(relative, buffer));
    }
  }

  await walk(root);
  files.sort((left, right) => left.path.localeCompare(right.path));

  if (options.requirePackManifest !== false) {
    const manifest = files.find((file) => file.path === "dryv.pack.yaml");
    if (manifest === undefined)
      throw new TypeError("resolved pack does not contain dryv.pack.yaml");
    if (manifest.kind !== "text")
      throw new TypeError("dryv.pack.yaml must be UTF-8 text");
  }

  return Object.freeze({
    root,
    files: Object.freeze([...files]),
    contentDigest: digestFiles(files),
    byteLength,
  });
}
