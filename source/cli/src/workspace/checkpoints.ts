import { cp, mkdir, readdir, readFile, rm, stat } from "node:fs/promises";
import path from "node:path";
import {
  atomicCheckpointWrite,
  checkpointDigest,
  portableCheckpointPath,
  readCheckpointObject,
  safeCheckpointPath,
  writeCheckpointObject,
} from "./checkpoint-objects.ts";
import { projectKey, resolveStorageRoots } from "./storage.ts";

export interface CheckpointSettings {
  readonly storage: "local" | "repository";
  readonly path: string;
  readonly track: readonly string[];
}
export interface CheckpointFile {
  readonly path: string;
  readonly digest: string;
  readonly pack: string | null;
  readonly generatedDigest: string | null;
}
export interface InputFingerprint {
  readonly path: string;
  readonly digest: string;
}
export interface ApprovedCheckpoint {
  readonly scope: string;
  readonly apps: readonly string[];
  readonly stores: readonly string[];
  readonly packs: readonly string[];
  readonly sources: Readonly<Record<string, string>>;
  readonly sourceFormats: Readonly<Record<string, "json" | "yaml" | "jsonl">>;
  readonly inputs: readonly InputFingerprint[];
  readonly files: readonly CheckpointFile[];
  readonly evidenceDigest: string;
}
export interface CheckpointIndex {
  readonly version: "dryv.checkpoint/v1alpha1";
  readonly scopes: Readonly<Record<string, ApprovedCheckpoint>>;
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function strings(value: unknown, label: string): string[] {
  if (
    !Array.isArray(value) ||
    value.some((item) => typeof item !== "string" || !item)
  )
    throw new TypeError(`invalid checkpoint ${label}`);
  return [...value] as string[];
}
function digest(value: unknown): string {
  if (typeof value !== "string" || !/^sha256:[a-f0-9]{64}$/.test(value))
    throw new TypeError("invalid checkpoint digest");
  return value;
}
export function parseCheckpointSettings(
  value: unknown,
  workingPath = "dryv",
): CheckpointSettings {
  if (value === undefined)
    return {
      storage: "local",
      path: `${workingPath}/.dryv/checkpoints`,
      track: [],
    };
  if (!record(value)) throw new TypeError("checkpoints must be a mapping");
  if (
    Object.keys(value).some(
      (key) => !["storage", "path", "track"].includes(key),
    )
  )
    throw new TypeError("unknown checkpoint setting");
  const storage = value.storage ?? "local";
  if (storage !== "local" && storage !== "repository")
    throw new TypeError("checkpoint storage must be local or repository");
  const location = value.path ?? `${workingPath}/.dryv/checkpoints`;
  if (typeof location !== "string")
    throw new TypeError("checkpoint path must be a string");
  return {
    storage,
    path: portableCheckpointPath(location),
    track: strings(value.track ?? [], "track paths").map(
      portableCheckpointPath,
    ),
  };
}
export function parseCheckpointIndex(value: unknown): CheckpointIndex {
  if (
    !record(value) ||
    value.version !== "dryv.checkpoint/v1alpha1" ||
    !record(value.scopes)
  )
    throw new TypeError("invalid checkpoint index");
  const scopes: Record<string, ApprovedCheckpoint> = {};
  for (const [key, item] of Object.entries(value.scopes)) {
    if (
      !record(item) ||
      item.scope !== key ||
      !record(item.sources) ||
      !record(item.sourceFormats) ||
      !Array.isArray(item.files) ||
      !Array.isArray(item.inputs)
    )
      throw new TypeError("invalid checkpoint scope");
    const sourceFormats: Record<string, "json" | "yaml" | "jsonl"> = {};
    for (const [name, format] of Object.entries(item.sourceFormats)) {
      if (format !== "json" && format !== "yaml" && format !== "jsonl")
        throw new TypeError("invalid checkpoint IR format");
      sourceFormats[name] = format;
    }
    const sources: Record<string, string> = {};
    for (const [name, value] of Object.entries(item.sources)) {
      sources[name] = digest(value);
      if (sourceFormats[name] === undefined)
        throw new TypeError("missing checkpoint IR format");
    }
    const files = item.files.map((file) => {
      if (
        !record(file) ||
        typeof file.path !== "string" ||
        !(file.pack === null || typeof file.pack === "string")
      )
        throw new TypeError("invalid checkpoint file");
      return {
        path: portableCheckpointPath(file.path),
        digest: digest(file.digest),
        pack: file.pack,
        generatedDigest:
          file.generatedDigest === null ? null : digest(file.generatedDigest),
      };
    });
    const inputs = item.inputs.map((input) => {
      if (!record(input) || typeof input.path !== "string")
        throw new TypeError("invalid checkpoint input");
      return {
        path: portableCheckpointPath(input.path),
        digest: digest(input.digest),
      };
    });
    if (
      new Set(files.map((file) => file.path)).size !== files.length ||
      new Set(inputs.map((input) => input.path)).size !== inputs.length
    )
      throw new TypeError("duplicate checkpoint path");
    scopes[key] = {
      scope: key,
      apps: strings(item.apps, "apps"),
      stores: strings(item.stores, "stores"),
      packs: strings(item.packs, "packs"),
      sources,
      sourceFormats,
      inputs,
      files,
      evidenceDigest: digest(item.evidenceDigest),
    };
  }
  return { version: "dryv.checkpoint/v1alpha1", scopes };
}

export async function checkpointRoot(
  root: string,
  settings: CheckpointSettings,
  create = true,
): Promise<string> {
  if (settings.storage === "repository") {
    const location = await safeCheckpointPath(
      root,
      `${settings.path}/index.json`,
      create,
    );
    return path.dirname(location);
  }
  const location = path.join(
    resolveStorageRoots().state,
    "approved",
    projectKey(root),
  );
  if (create) await mkdir(location, { recursive: true });
  return location;
}
/**
 * Give a new checkout its own copy of another's local approved checkpoints. An
 * existing copy is kept and the source is only read.
 */
export async function inheritCheckpoints(
  source: string,
  root: string,
): Promise<void> {
  const settings = parseCheckpointSettings(undefined);
  const from = await checkpointRoot(source, settings, false);
  const to = await checkpointRoot(root, settings, false);
  const exists = (directory: string) =>
    stat(directory).then(
      () => true,
      () => false,
    );
  if (!(await exists(from)) || (await exists(to))) return;
  await cp(from, to, {
    recursive: true,
    filter: (entry) => path.basename(entry) !== "write.lock",
  });
}
export async function readCheckpointIndex(
  directory: string,
): Promise<CheckpointIndex> {
  try {
    return parseCheckpointIndex(
      JSON.parse(
        await readFile(
          await safeCheckpointPath(directory, "index.json"),
          "utf8",
        ),
      ),
    );
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return { version: "dryv.checkpoint/v1alpha1", scopes: {} };
    throw error;
  }
}
export async function withCheckpointLock<T>(
  directory: string,
  action: () => Promise<T>,
): Promise<T> {
  const lock = await safeCheckpointPath(directory, "write.lock");
  await mkdir(lock);
  try {
    return await action();
  } finally {
    await rm(lock, { recursive: true });
  }
}
export async function writeApprovedCheckpoint(
  directory: string,
  checkpoint: ApprovedCheckpoint,
): Promise<void> {
  await writeApprovedCheckpoints(directory, [checkpoint]);
}
export async function writeApprovedCheckpoints(
  directory: string,
  checkpoints: readonly ApprovedCheckpoint[],
): Promise<void> {
  await withCheckpointLock(directory, async () => {
    const previous = await readCheckpointIndex(directory);
    const normalized = parseCheckpointIndex({
      version: "dryv.checkpoint/v1alpha1",
      scopes: {
        ...previous.scopes,
        ...Object.fromEntries(
          checkpoints.map((checkpoint) => [checkpoint.scope, checkpoint]),
        ),
      },
    });
    for (const checkpoint of checkpoints) {
      for (const digest of [
        ...Object.values(checkpoint.sources),
        ...checkpoint.files.map((file) => file.digest),
        checkpoint.evidenceDigest,
      ])
        await readCheckpointObject(directory, digest);
    }
    const ordered = {
      ...normalized,
      scopes: Object.fromEntries(
        Object.entries(normalized.scopes).sort(([a], [b]) =>
          a < b ? -1 : a > b ? 1 : 0,
        ),
      ),
    };
    await atomicCheckpointWrite(
      directory,
      "index.json",
      `${JSON.stringify(ordered, null, 2)}\n`,
    );
  });
}
export async function pruneCheckpointObjects(
  directory: string,
): Promise<number> {
  const lock = await safeCheckpointPath(directory, "write.lock");
  await mkdir(lock);
  try {
    const index = await readCheckpointIndex(directory);
    const successful = await readFile(
      await safeCheckpointPath(directory, "successful.json"),
      "utf8",
    )
      .then((text) => parseCheckpointIndex(JSON.parse(text)))
      .catch((error: unknown) => {
        if (
          error instanceof Error &&
          "code" in error &&
          error.code === "ENOENT"
        )
          return { version: "dryv.checkpoint/v1alpha1" as const, scopes: {} };
        throw error;
      });
    const reachable = new Set(
      [...Object.values(index.scopes), ...Object.values(successful.scopes)]
        .flatMap((scope) => [
          ...Object.values(scope.sources),
          ...scope.files.map((file) => file.digest),
          scope.evidenceDigest,
        ])
        .map((digest) => `${digest.slice(7)}.gz`),
    );
    const objects = await safeCheckpointPath(directory, "objects");
    let deleted = 0;
    for (const name of await readdir(objects).catch((error: unknown) => {
      if (error instanceof Error && "code" in error && error.code === "ENOENT")
        return [];
      throw error;
    })) {
      if (/^[a-f0-9]{64}\.gz$/.test(name) && !reachable.has(name)) {
        await rm(await safeCheckpointPath(directory, `objects/${name}`));
        deleted++;
      }
    }
    return deleted;
  } finally {
    await rm(lock, { recursive: true });
  }
}
export { checkpointDigest, readCheckpointObject, writeCheckpointObject };
