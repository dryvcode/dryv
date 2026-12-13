import { afterEach, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import type { DryvApiClient } from "#root/src/api/client.js";
import { runAuthoringCompiler } from "#root/src/authoring/runner.js";

const roots: string[] = [];
afterEach(() => {
  for (const root of roots.splice(0))
    rmSync(root, { recursive: true, force: true });
});

async function framesFromFailingCompiler(frame: string): Promise<string[]> {
  const root = mkdtempSync(path.join(os.tmpdir(), "dryv-runner-"));
  roots.push(root);
  const compiler = path.join(root, "compiler.js");
  writeFileSync(
    compiler,
    `#!/usr/bin/env node\nconsole.log(${JSON.stringify(frame)});\nprocess.exitCode = 1;\n`,
  );
  const frames: string[] = [];
  const client = {
    ingestAuthoring: async (
      _session: string,
      _build: string,
      stream: AsyncIterable<string>,
    ) => {
      for await (const line of stream) frames.push(line);
      return {};
    },
  } as unknown as DryvApiClient;
  await runAuthoringCompiler({
    client,
    root,
    sessionId: "session",
    buildId: "build",
    plan: {
      compilerExecutable: compiler,
      sourceBoundary: ".",
      entrypoint: "author.py",
      authoringProtocolVersion: "dryv.authoring/v1alpha1",
      runtimeIRVersion: "dryv.ir/v1alpha1",
    } as Parameters<typeof runAuthoringCompiler>[0]["plan"],
  });
  return frames;
}

test("a compiler error frame reaches the Engine instead of the exit status", async () => {
  const frame = '{"message":"author.py:2: NameError","type":"error"}';
  expect(await framesFromFailingCompiler(frame)).toEqual([frame]);
});

test("a compiler that fails without an error frame reports its exit status", async () => {
  await expect(
    framesFromFailingCompiler('{"type":"provider-hello"}'),
  ).rejects.toThrow("exited with status 1");
});
