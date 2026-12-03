import { createHash, randomUUID } from "node:crypto";
import {
  lstat,
  mkdir,
  readFile,
  realpath,
  rename,
  unlink,
  writeFile,
} from "node:fs/promises";
import path from "node:path";
import { gunzipSync, gzipSync } from "node:zlib";

const MAX_CHECKPOINT_OBJECT_MIB = 256;
const MAX_CHECKPOINT_OBJECT_BYTES = MAX_CHECKPOINT_OBJECT_MIB * 1024 * 1024;

export const checkpointDigest = (bytes: Uint8Array | string): string =>
  `sha256:${createHash("sha256").update(bytes).digest("hex")}`;

export function portableCheckpointPath(value: string): string {
  if (
    !value ||
    value.includes("\\") ||
    value.startsWith("/") ||
    /^[A-Za-z]:/.test(value) ||
    value.split("/").some((part) => !part || part === "." || part === "..")
  )
    throw new TypeError(
      `checkpoint path must be portable and relative: ${value}`,
    );
  return value;
}

export async function safeCheckpointPath(
  root: string,
  relative: string,
  createParents = false,
): Promise<string> {
  portableCheckpointPath(relative);
  const base = await realpath(root);
  let current = base;
  const parts = relative.split("/");
  for (let i = 0; i < parts.length; i++) {
    current = path.join(current, parts[i]!);
    try {
      const stat = await lstat(current);
      if (stat.isSymbolicLink())
        throw new TypeError(
          `checkpoint path crosses a symbolic link: ${relative}`,
        );
      if (i < parts.length - 1 && !stat.isDirectory())
        throw new TypeError(
          `checkpoint parent is not a directory: ${relative}`,
        );
    } catch (error: unknown) {
      if (
        !(error instanceof Error && "code" in error && error.code === "ENOENT")
      )
        throw error;
      if (createParents && i < parts.length - 1) await mkdir(current);
    }
  }
  return current;
}

export async function atomicCheckpointWrite(
  root: string,
  relative: string,
  bytes: Uint8Array | string,
): Promise<void> {
  const target = await safeCheckpointPath(root, relative, true);
  const temporary = `${target}.${randomUUID()}.tmp`;
  try {
    await writeFile(temporary, bytes, { flag: "wx" });
    await rename(temporary, target);
  } finally {
    await unlink(temporary).catch(() => undefined);
  }
}

function objectName(digest: string): string {
  if (!/^sha256:[a-f0-9]{64}$/.test(digest))
    throw new TypeError("invalid checkpoint object digest");
  return `objects/${digest.slice(7)}.gz`;
}

export async function readCheckpointObject(
  root: string,
  digest: string,
): Promise<Uint8Array> {
  const compressed = await readFile(
    await safeCheckpointPath(root, objectName(digest)),
  );
  const bytes = gunzipSync(compressed, {
    maxOutputLength: MAX_CHECKPOINT_OBJECT_BYTES,
  });
  if (checkpointDigest(bytes) !== digest)
    throw new TypeError(`checkpoint object is corrupt: ${digest}`);
  return bytes;
}

export async function writeCheckpointObject(
  root: string,
  bytes: Uint8Array | string,
): Promise<string> {
  const buffer = typeof bytes === "string" ? Buffer.from(bytes) : bytes;
  if (buffer.byteLength > MAX_CHECKPOINT_OBJECT_BYTES)
    throw new TypeError(
      `checkpoint object exceeds ${MAX_CHECKPOINT_OBJECT_MIB} MiB`,
    );
  const digest = checkpointDigest(buffer);
  try {
    await readCheckpointObject(root, digest);
    return digest;
  } catch (error: unknown) {
    if (!(error instanceof Error && "code" in error && error.code === "ENOENT"))
      throw error;
  }
  await atomicCheckpointWrite(
    root,
    objectName(digest),
    gzipSync(buffer, { level: 6 }),
  );
  return digest;
}
