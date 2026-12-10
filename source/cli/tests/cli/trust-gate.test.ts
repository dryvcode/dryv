import { expect, test } from "bun:test";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { defaultInteractionPolicy } from "#root/src/cli/interaction.js";
import { ensureWorkspaceTrust } from "#root/src/cli/trust-gate.js";
import {
  trustWorkspace,
  workspaceTrustStatus,
} from "#root/src/workspace/trust.js";

async function fixture(): Promise<{
  readonly root: string;
  readonly env: NodeJS.ProcessEnv;
  readonly cleanup: () => Promise<void>;
}> {
  const base = await mkdtemp(path.join(os.tmpdir(), "dryv-trust-gate-"));
  const root = path.join(base, "project");
  await Bun.$`mkdir -p ${root}`.quiet();
  return {
    root,
    env: { ...process.env, DRYV_STATE_HOME: path.join(base, "state") },
    cleanup: async () => rm(base, { recursive: true, force: true }),
  };
}

test("fresh interactive workspace prompts once and persists trust", async () => {
  const { root, env, cleanup } = await fixture();
  try {
    let prompts = 0;
    const policy = defaultInteractionPolicy({
      input: true,
      yes: false,
      json: false,
      quiet: false,
      stdinTTY: true,
      stdoutTTY: true,
      ci: false,
    });

    const result = await ensureWorkspaceTrust(
      root,
      policy,
      async () => {
        prompts += 1;
        return true;
      },
      env,
    );

    expect(result.status).toBe("trusted");
    expect(result.granted).toBe(true);
    expect(prompts).toBe(1);
    expect((await workspaceTrustStatus(root, env)).trusted).toBe(true);
  } finally {
    await cleanup();
  }
});

test("already trusted workspace continues without prompting", async () => {
  const { root, env, cleanup } = await fixture();
  try {
    await trustWorkspace(root, env);
    let prompts = 0;
    const policy = defaultInteractionPolicy({
      input: true,
      yes: false,
      json: false,
      quiet: false,
      stdinTTY: true,
      stdoutTTY: true,
      ci: false,
    });

    const result = await ensureWorkspaceTrust(
      root,
      policy,
      async () => {
        prompts += 1;
        return true;
      },
      env,
    );

    expect(result.status).toBe("trusted");
    expect(result.granted).toBe(false);
    expect(prompts).toBe(0);
  } finally {
    await cleanup();
  }
});

test("non-interactive workspace returns trust-required without granting", async () => {
  const { root, env, cleanup } = await fixture();
  try {
    let prompts = 0;
    const policy = defaultInteractionPolicy({
      input: false,
      yes: false,
      json: true,
      quiet: false,
      stdinTTY: true,
      stdoutTTY: true,
      ci: false,
    });

    const result = await ensureWorkspaceTrust(
      root,
      policy,
      async () => {
        prompts += 1;
        return true;
      },
      env,
    );

    expect(result.status).toBe("required");
    expect(result.granted).toBe(false);
    expect(prompts).toBe(0);
    expect((await workspaceTrustStatus(root, env)).trusted).toBe(false);
  } finally {
    await cleanup();
  }
});

test("declining the automatic prompt keeps the workspace untrusted", async () => {
  const { root, env, cleanup } = await fixture();
  try {
    const policy = defaultInteractionPolicy({
      input: true,
      yes: false,
      json: false,
      quiet: false,
      stdinTTY: true,
      stdoutTTY: true,
      ci: false,
    });

    const result = await ensureWorkspaceTrust(
      root,
      policy,
      async () => false,
      env,
    );

    expect(result.status).toBe("declined");
    expect(result.granted).toBe(false);
    expect((await workspaceTrustStatus(root, env)).trusted).toBe(false);
  } finally {
    await cleanup();
  }
});
