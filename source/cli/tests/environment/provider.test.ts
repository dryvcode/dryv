import { expect, test } from "bun:test";
import { chmod, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { LocalEnvironmentExecutor } from "#root/src/environment/local.js";

async function withProviderExecutable(
  version: string,
  exercise: (
    root: string,
    dryvHome: string,
    executablePath: string,
  ) => Promise<void>,
): Promise<void> {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-provider-root-"));
  const dryvHome = await mkdtemp(path.join(os.tmpdir(), "dryv-provider-home-"));
  const bin = path.join(root, "bin");
  await mkdir(bin, { recursive: true });
  const executablePath = path.join(bin, "dryv-test-provider");
  await writeFile(
    executablePath,
    `#!/bin/sh\nprintf 'dryv-test-provider ${version}\\n'\n`,
    "utf8",
  );
  await chmod(executablePath, 0o755);

  const previousPath = process.env.PATH;
  process.env.PATH = `${bin}${path.delimiter}${previousPath ?? ""}`;
  try {
    await exercise(root, dryvHome, executablePath);
  } finally {
    if (previousPath === undefined) delete process.env.PATH;
    else process.env.PATH = previousPath;
    await rm(root, { recursive: true, force: true });
    await rm(dryvHome, { recursive: true, force: true });
  }
}

test("provider.ensure reuses a PATH executable only when its version matches", async () => {
  if (process.platform === "win32") return;

  await withProviderExecutable(
    "1.2.3",
    async (root, dryvHome, executablePath) => {
      const executor = new LocalEnvironmentExecutor({ root, dryvHome });
      const result = await executor.execute({
        operation: "provider.ensure",
        requirementId: "provider.ensure.test",
        reason: "test an existing provider executable",
        kind: "authoring-compiler",
        implementation: "dryv.test",
        ecosystem: "unsupported",
        package: "unused-package",
        version: "1.2.3",
        executable: "dryv-test-provider",
        authorVersion: "0.2.1",
        authorCompatibility: ">=0.2,<0.3",
      });

      expect(result.failure).toBeUndefined();
      expect(result.result?.operation).toBe("provider.ensure");
      if (result.result?.operation !== "provider.ensure") {
        throw new TypeError("expected provider.ensure result");
      }
      expect(result.result.fact.executable).toBe(executablePath);
      expect(result.result.fact.ready).toBe(true);
      expect(result.result.fact.authorCompatible).toBe(true);
    },
  );
});

test("provider.ensure rejects a PATH executable with the wrong version", async () => {
  if (process.platform === "win32") return;

  await withProviderExecutable("1.2.3", async (root, dryvHome) => {
    const executor = new LocalEnvironmentExecutor({ root, dryvHome });
    const result = await executor.execute({
      operation: "provider.ensure",
      requirementId: "provider.ensure.test",
      reason: "test an incompatible provider executable",
      kind: "authoring-compiler",
      implementation: "dryv.test",
      ecosystem: "unsupported",
      package: "unused-package",
      version: "2.0.0",
      executable: "dryv-test-provider",
    });

    expect(result.result).toBeUndefined();
    expect(result.failure?.status).toBe("failed");
    expect(result.failure?.message).toContain("unsupported provider ecosystem");
  });
});

test("provider.ensure prefers the compiler installed in the project's Python environment", async () => {
  if (process.platform === "win32") return;

  await withProviderExecutable("1.2.3", async (root, dryvHome) => {
    const venvBin = path.join(root, ".venv", "bin");
    await mkdir(venvBin, { recursive: true });
    await writeFile(path.join(venvBin, "python"), "#!/bin/sh\n", "utf8");
    const local = path.join(venvBin, "dryv-test-provider");
    await writeFile(
      local,
      "#!/bin/sh\nprintf 'dryv-test-provider 1.2.3\\n'\n",
      "utf8",
    );
    await chmod(local, 0o755);
    const previous = {
      python: process.env.DRYV_PROJECT_PYTHON,
      venv: process.env.VIRTUAL_ENV,
    };
    delete process.env.DRYV_PROJECT_PYTHON;
    delete process.env.VIRTUAL_ENV;
    try {
      const executor = new LocalEnvironmentExecutor({ root, dryvHome });
      const result = await executor.execute({
        operation: "provider.ensure",
        requirementId: "provider.ensure.test",
        reason: "test",
        kind: "authoring-compiler",
        implementation: "dryv.python",
        ecosystem: "pypi",
        package: "dryv-test-provider",
        version: "1.2.3",
        executable: "dryv-test-provider",
      });
      expect(JSON.stringify(result.result)).toContain(local);
    } finally {
      if (previous.python !== undefined)
        process.env.DRYV_PROJECT_PYTHON = previous.python;
      if (previous.venv !== undefined) process.env.VIRTUAL_ENV = previous.venv;
    }
  });
});
