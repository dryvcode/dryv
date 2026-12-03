import { expect, test } from "bun:test";
import { chmod, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { LocalEnvironmentExecutor } from "#root/src/environment/local.js";

test("provider.ensure reuses a compatible project-local npm executable", async () => {
  if (process.platform === "win32") return;

  const root = await mkdtemp(
    path.join(os.tmpdir(), "dryv-project-provider-root-"),
  );
  const dryvHome = await mkdtemp(
    path.join(os.tmpdir(), "dryv-project-provider-home-"),
  );
  const bin = path.join(root, "node_modules", ".bin");
  const executable = path.join(bin, "dryv-test-provider");

  await mkdir(bin, { recursive: true });
  await writeFile(
    executable,
    "#!/bin/sh\nprintf 'dryv-test-provider 1.2.3\\n'\n",
    "utf8",
  );
  await chmod(executable, 0o755);

  try {
    const executor = new LocalEnvironmentExecutor({ root, dryvHome });
    const result = await executor.execute({
      operation: "provider.ensure",
      requirementId: "provider.ensure.project-local",
      reason: "reuse a project-local provider",
      kind: "authoring-compiler",
      implementation: "dryv.test",
      ecosystem: "npm",
      package: "package-that-must-not-be-installed",
      version: "1.2.3",
      executable: "dryv-test-provider",
    });

    expect(result.failure).toBeUndefined();
    expect(result.result?.operation).toBe("provider.ensure");
    if (result.result?.operation !== "provider.ensure") {
      throw new TypeError("expected provider.ensure result");
    }
    expect(result.result.fact.executable).toBe(executable);
    expect(result.result.fact.ready).toBe(true);
  } finally {
    await rm(root, { recursive: true, force: true });
    await rm(dryvHome, { recursive: true, force: true });
  }
});
