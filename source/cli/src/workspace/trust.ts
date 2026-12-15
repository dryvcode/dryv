import { createHash } from "node:crypto";
import { mkdir, readFile, realpath, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import { workspacePath } from "#root/shared/project-config.js";
import {
  collectResourceDirectory,
  resolveDeclaredPath,
} from "#root/src/resources/files.js";
import { resolveStorageRoots } from "./storage.ts";

export const TRUST_VERSION = "dryv.workspace-trust/v1alpha1" as const;

export class WorkspaceTrustRecord {
  constructor(
    readonly version: typeof TRUST_VERSION,
    readonly canonicalPath: string,
    readonly trustedAt: string,
    /** Digest of the pack sources, actions and commands that were approved. */
    readonly inputs: string,
    /** The checkout whose grant this one was transferred from. */
    readonly inheritedFrom: string | null = null,
  ) {
    Object.freeze(this);
  }
}

export class WorkspaceTrustStatus {
  constructor(
    readonly trusted: boolean,
    readonly canonicalPath: string,
    readonly statePath: string,
    readonly record: WorkspaceTrustRecord | null,
  ) {
    Object.freeze(this);
  }
}

export class WorkspaceTrustRequired extends Error {
  constructor(readonly status: WorkspaceTrustStatus) {
    super(`workspace is not trusted: ${status.canonicalPath}`);
    this.name = "WorkspaceTrustRequired";
  }
}

export class WorkspaceTrustNotInheritable extends Error {
  constructor(reason: string) {
    super(`workspace trust cannot be inherited: ${reason}`);
    this.name = "WorkspaceTrustNotInheritable";
  }
}

interface ExecutionInputs {
  readonly digest: string;
  /** False when a pack source can change without its declaration changing. */
  readonly pinned: boolean;
}

async function optionalText(file: string): Promise<string | null> {
  try {
    return await readFile(file, "utf8");
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return null;
    throw error;
  }
}

function mapping(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null
    ? (value as Record<string, unknown>)
    : {};
}

async function packDigest(directory: string): Promise<string> {
  try {
    const collected = await collectResourceDirectory(
      directory,
      {},
      { requirePackManifest: false },
    );
    return collected.contentDigest;
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return "missing";
    throw error;
  }
}

/**
 * The project file, which declares actions, commands and pack sources, its resolution
 * lock and the content of every local pack.
 */
async function executionInputs(root: string): Promise<ExecutionInputs> {
  const digest = createHash("sha256");
  let pinned = true;
  const add = (name: string, value: string | null): void => {
    digest.update(JSON.stringify([name, value]));
  };

  const usage = await optionalText(path.join(root, "dryv.yaml"));
  add("dryv.yaml", usage);
  let document: Record<string, unknown> = {};
  try {
    document = mapping(YAML.parse(usage ?? ""));
  } catch {
    // An unreadable project file is still covered by its text above.
    pinned = false;
  }
  const workspace = workspacePath(mapping(document.workspace).path);
  add("lock", await optionalText(path.join(root, workspace, "dryv.lock.yaml")));

  const packs = mapping(mapping(document.sources).packs);
  for (const name of Object.keys(packs).sort()) {
    const source = mapping(packs[name]);
    if (typeof source.path === "string") {
      add(
        name,
        await packDigest(resolveDeclaredPath(root, source.path, "pack path")),
      );
    } else if (!/^[a-f0-9]{40}$/.test(String(source.ref))) {
      pinned = false;
    }
  }
  // A pack under development is itself the workspace that runs its actions.
  if ((await optionalText(path.join(root, "dryv.pack.yaml"))) !== null)
    add("pack", await packDigest(root));

  return { digest: `sha256:${digest.digest("hex")}`, pinned };
}

async function canonicalWorkspacePath(root: string): Promise<string> {
  return await realpath(root);
}

function trustRecordPath(
  canonicalPath: string,
  env: NodeJS.ProcessEnv = process.env,
): string {
  const digest = createHash("sha256").update(canonicalPath).digest("hex");
  return path.join(
    resolveStorageRoots(env).state,
    "trusted-workspaces",
    `${digest}.json`,
  );
}

function parseTrustRecord(value: unknown): WorkspaceTrustRecord | null {
  if (typeof value !== "object" || value === null) return null;
  const record = value as Record<string, unknown>;
  if (record.version !== TRUST_VERSION) return null;
  if (
    typeof record.canonicalPath !== "string" ||
    typeof record.trustedAt !== "string" ||
    typeof record.inputs !== "string"
  )
    return null;
  return new WorkspaceTrustRecord(
    TRUST_VERSION,
    record.canonicalPath,
    record.trustedAt,
    record.inputs,
    typeof record.inheritedFrom === "string" ? record.inheritedFrom : null,
  );
}

async function readTrustRecord(
  statePath: string,
): Promise<WorkspaceTrustRecord | null> {
  try {
    return parseTrustRecord(JSON.parse(await readFile(statePath, "utf8")));
  } catch {
    return null;
  }
}

/** A transferred grant lasts only while the grant it came from still stands. */
async function sourceGrantStands(
  record: WorkspaceTrustRecord,
  env: NodeJS.ProcessEnv,
): Promise<boolean> {
  if (record.inheritedFrom === null) return true;
  const source = await readTrustRecord(
    trustRecordPath(record.inheritedFrom, env),
  );
  return source?.inheritedFrom === null && source.inputs === record.inputs;
}

export async function workspaceTrustStatus(
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const canonicalPath = await canonicalWorkspacePath(root);
  const statePath = trustRecordPath(canonicalPath, env);
  const record = await readTrustRecord(statePath);
  let trusted = false;
  if (record?.canonicalPath === canonicalPath) {
    try {
      trusted =
        (await executionInputs(canonicalPath)).digest === record.inputs &&
        (await sourceGrantStands(record, env));
    } catch {
      trusted = false;
    }
  }
  return new WorkspaceTrustStatus(
    trusted,
    canonicalPath,
    statePath,
    trusted ? record : null,
  );
}

async function writeTrustRecord(
  record: WorkspaceTrustRecord,
  env: NodeJS.ProcessEnv,
): Promise<WorkspaceTrustStatus> {
  const statePath = trustRecordPath(record.canonicalPath, env);
  await mkdir(path.dirname(statePath), { recursive: true });
  await writeFile(statePath, `${JSON.stringify(record, null, 2)}\n`, {
    mode: 0o600,
  });
  return new WorkspaceTrustStatus(
    true,
    record.canonicalPath,
    statePath,
    record,
  );
}

export async function trustWorkspace(
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const canonicalPath = await canonicalWorkspacePath(root);
  return await writeTrustRecord(
    new WorkspaceTrustRecord(
      TRUST_VERSION,
      canonicalPath,
      new Date().toISOString(),
      (await executionInputs(canonicalPath)).digest,
    ),
    env,
  );
}

/**
 * Transfer a direct grant to another checkout with the same execution inputs. The
 * new grant cannot be passed on, ends with its source and never replaces a grant.
 */
export async function inheritWorkspaceTrust(
  sourceRoot: string,
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const current = await workspaceTrustStatus(root, env);
  if (current.trusted) return current;
  const source = await workspaceTrustStatus(sourceRoot, env);
  if (source.record === null)
    throw new WorkspaceTrustNotInheritable("the source is not trusted");
  if (source.record.inheritedFrom !== null)
    throw new WorkspaceTrustNotInheritable("the source grant is inherited");
  const inputs = await executionInputs(current.canonicalPath);
  if (!inputs.pinned)
    throw new WorkspaceTrustNotInheritable(
      "a pack source is not pinned to local content or a commit",
    );
  if (inputs.digest !== source.record.inputs)
    throw new WorkspaceTrustNotInheritable(
      "pack sources, actions or commands differ from the approved ones",
    );
  return await writeTrustRecord(
    new WorkspaceTrustRecord(
      TRUST_VERSION,
      current.canonicalPath,
      new Date().toISOString(),
      inputs.digest,
      source.canonicalPath,
    ),
    env,
  );
}

export async function revokeWorkspaceTrust(
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const status = await workspaceTrustStatus(root, env);
  await rm(status.statePath, { force: true });
  return new WorkspaceTrustStatus(
    false,
    status.canonicalPath,
    status.statePath,
    null,
  );
}

export async function requireWorkspaceTrust(
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const status = await workspaceTrustStatus(root, env);
  if (!status.trusted) throw new WorkspaceTrustRequired(status);
  return status;
}

export function trustRequiredResult(
  status: WorkspaceTrustStatus,
): Record<string, unknown> {
  return {
    version: "dryv.trust-required/v1alpha1",
    status: "trust-required",
    workspace: status.canonicalPath,
    message:
      "This workspace is not trusted for project-controlled Dryv execution.",
    next: "Interactive commands prompt automatically. For non-interactive use, run dryv trust --yes --root <path> first.",
  };
}
