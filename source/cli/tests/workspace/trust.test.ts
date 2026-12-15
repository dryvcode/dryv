import { expect, test } from "bun:test";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import {
  inheritWorkspaceTrust,
  requireWorkspaceTrust,
  revokeWorkspaceTrust,
  TRUST_VERSION,
  trustRequiredResult,
  trustWorkspace,
  WorkspaceTrustNotInheritable,
  WorkspaceTrustRequired,
  workspaceTrustStatus,
} from "#root/src/workspace/trust.js";

async function fixture(): Promise<{
  readonly root: string;
  readonly state: string;
  readonly env: NodeJS.ProcessEnv;
}> {
  const base = await mkdtemp(path.join(os.tmpdir(), "dryv-trust-"));
  const root = path.join(base, "project");
  const state = path.join(base, "state");
  await Bun.$`mkdir -p ${root} ${state}`.quiet();
  return { root, state, env: { ...process.env, DRYV_STATE_HOME: state } };
}

test("fresh workspace is untrusted and trust is stored outside the repository", async () => {
  const { root, state, env } = await fixture();
  try {
    const fresh = await workspaceTrustStatus(root, env);
    expect(fresh.trusted).toBe(false);
    expect(fresh.statePath.startsWith(root)).toBe(false);
    expect(fresh.statePath.startsWith(state)).toBe(true);

    const trusted = await trustWorkspace(root, env);
    expect(trusted.trusted).toBe(true);
    expect(trusted.record?.version).toBe(TRUST_VERSION);
    expect(await workspaceTrustStatus(root, env)).toMatchObject({
      trusted: true,
    });

    const record = JSON.parse(
      await readFile(trusted.statePath, "utf8"),
    ) as Record<string, unknown>;
    expect(record.canonicalPath).toBe(trusted.canonicalPath);
    expect(JSON.stringify(record)).not.toContain("TOKEN");
    expect(JSON.stringify(record)).not.toContain("PASSWORD");
  } finally {
    await rm(path.dirname(root), { recursive: true, force: true });
  }
});

test("trust can be revoked and copied paths do not inherit trust", async () => {
  const { root, env } = await fixture();
  try {
    await trustWorkspace(root, env);
    expect((await workspaceTrustStatus(root, env)).trusted).toBe(true);
    expect((await revokeWorkspaceTrust(root, env)).trusted).toBe(false);
    expect((await workspaceTrustStatus(root, env)).trusted).toBe(false);

    await trustWorkspace(root, env);
    const copy = path.join(path.dirname(root), "copy");
    await Bun.$`cp -R ${root} ${copy}`.quiet();
    expect((await workspaceTrustStatus(copy, env)).trusted).toBe(false);
  } finally {
    await rm(path.dirname(root), { recursive: true, force: true });
  }
});

test("require workspace trust reports a structured machine-readable result", async () => {
  const { root, env } = await fixture();
  try {
    await expect(requireWorkspaceTrust(root, env)).rejects.toThrow(
      WorkspaceTrustRequired,
    );
    const status = await workspaceTrustStatus(root, env);
    expect(trustRequiredResult(status)).toEqual({
      version: "dryv.trust-required/v1alpha1",
      status: "trust-required",
      workspace: status.canonicalPath,
      message:
        "This workspace is not trusted for project-controlled Dryv execution.",
      next: "Interactive commands prompt automatically. For non-interactive use, run dryv trust --yes --root <path> first.",
    });
  } finally {
    await rm(path.dirname(root), { recursive: true, force: true });
  }
});

test("a grant transfers to identical inputs and ends with any change", async () => {
  const { root, env } = await fixture();
  try {
    const child = path.join(path.dirname(root), "child");
    await Bun.write(
      path.join(root, "dryv.yaml"),
      "sources: { packs: { local: { path: packs } } }\n",
    );
    await Bun.write(path.join(root, "packs/dryv.pack.yaml"), "key: a\n");
    await Bun.$`cp -R ${root} ${child}`.quiet();
    await trustWorkspace(root, env);

    expect((await inheritWorkspaceTrust(root, child, env)).trusted).toBe(true);

    await Bun.write(path.join(child, "packs/dryv.pack.yaml"), "key: b\n");
    expect((await workspaceTrustStatus(child, env)).trusted).toBe(false);
    await expect(inheritWorkspaceTrust(root, child, env)).rejects.toThrow(
      WorkspaceTrustNotInheritable,
    );
  } finally {
    await rm(path.dirname(root), { recursive: true, force: true });
  }
});
