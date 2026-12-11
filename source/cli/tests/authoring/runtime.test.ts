import { afterEach, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  executableCommand,
  spawnProcess,
  streamText,
} from "#root/src/platform/process.js";

const roots: string[] = [];
afterEach(() => {
  for (const root of roots.splice(0))
    rmSync(root, { recursive: true, force: true });
});

test("a JS provider runs under the client runtime even when its shebang runtime is absent", async () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "dryv-runtime-"));
  roots.push(root);
  const executable = path.join(root, "compiler.js");
  writeFileSync(
    executable,
    '#!/usr/bin/env node\nconsole.log("provider ready");\n',
  );
  const command = executableCommand(executable, ["--version"]);
  expect(command[0]).toBe(process.execPath);
  const child = spawnProcess(command, { env: { ...process.env, PATH: root } });
  expect((await streamText(child.stdout)).trim()).toBe("provider ready");
  expect(await child.exited).toBe(0);
});

test("missing and non-JavaScript providers retain their command for ordinary spawn diagnostics", () => {
  expect(executableCommand("missing-provider", ["stdio"])).toEqual([
    "missing-provider",
    "stdio",
  ]);
});
