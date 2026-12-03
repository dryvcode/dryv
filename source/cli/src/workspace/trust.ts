import { createHash } from "node:crypto";
import { mkdir, readFile, realpath, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

export const TRUST_VERSION = "dryv.workspace-trust/v1alpha1" as const;

export class WorkspaceTrustRecord {
  constructor(
    readonly version: typeof TRUST_VERSION,
    readonly canonicalPath: string,
    readonly trustedAt: string,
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

function stateHome(env: NodeJS.ProcessEnv = process.env): string {
  if (env.DRYV_STATE_HOME !== undefined && env.DRYV_STATE_HOME.trim() !== "")
    return env.DRYV_STATE_HOME;
  if (env.XDG_STATE_HOME !== undefined && env.XDG_STATE_HOME.trim() !== "")
    return path.join(env.XDG_STATE_HOME, "dryv");
  if (
    process.platform === "win32" &&
    env.LOCALAPPDATA !== undefined &&
    env.LOCALAPPDATA.trim() !== ""
  ) {
    return path.join(env.LOCALAPPDATA, "Dryv");
  }
  if (process.platform === "darwin")
    return path.join(os.homedir(), "Library", "Application Support", "Dryv");
  return path.join(os.homedir(), ".local", "state", "dryv");
}

async function canonicalWorkspacePath(root: string): Promise<string> {
  return await realpath(root);
}

function trustRecordPath(
  canonicalPath: string,
  env: NodeJS.ProcessEnv = process.env,
): string {
  const digest = createHash("sha256").update(canonicalPath).digest("hex");
  return path.join(stateHome(env), "trusted-workspaces", `${digest}.json`);
}

function parseTrustRecord(value: unknown): WorkspaceTrustRecord | null {
  if (typeof value !== "object" || value === null) return null;
  const record = value as Record<string, unknown>;
  if (record.version !== TRUST_VERSION) return null;
  if (
    typeof record.canonicalPath !== "string" ||
    typeof record.trustedAt !== "string"
  )
    return null;
  return new WorkspaceTrustRecord(
    TRUST_VERSION,
    record.canonicalPath,
    record.trustedAt,
  );
}

export async function workspaceTrustStatus(
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const canonicalPath = await canonicalWorkspacePath(root);
  const statePath = trustRecordPath(canonicalPath, env);
  try {
    const parsed = JSON.parse(await readFile(statePath, "utf8")) as unknown;
    const record = parseTrustRecord(parsed);
    const trusted = record?.canonicalPath === canonicalPath;
    return new WorkspaceTrustStatus(
      trusted,
      canonicalPath,
      statePath,
      trusted ? record : null,
    );
  } catch {
    return new WorkspaceTrustStatus(false, canonicalPath, statePath, null);
  }
}

export async function trustWorkspace(
  root: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustStatus> {
  const canonicalPath = await canonicalWorkspacePath(root);
  const statePath = trustRecordPath(canonicalPath, env);
  const record = new WorkspaceTrustRecord(
    TRUST_VERSION,
    canonicalPath,
    new Date().toISOString(),
  );
  await mkdir(path.dirname(statePath), { recursive: true });
  await writeFile(statePath, `${JSON.stringify(record, null, 2)}\n`, {
    mode: 0o600,
  });
  return new WorkspaceTrustStatus(true, canonicalPath, statePath, record);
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
