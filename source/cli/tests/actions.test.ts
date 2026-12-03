import { afterEach, describe, expect, test } from "bun:test";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { ActionInvocation, ResolvedAction } from "#root/src/contracts/api.js";
import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  type ActionReporter,
  applyFileActions,
  runFinalActions,
} from "#root/src/workspace/actions.js";

const roots: string[] = [];
afterEach(async () => {
  await Promise.all(
    roots.splice(0).map((root) => rm(root, { recursive: true, force: true })),
  );
});

async function project(): Promise<string> {
  const root = await mkdtemp(path.join(tmpdir(), "dryv-actions-"));
  roots.push(root);
  return root;
}

const upper = new ResolvedAction(
  "format",
  "files",
  "app",
  ".",
  ["pack"],
  "node",
  ["src/a.ts"],
  [
    new ActionInvocation([
      "node",
      "-e",
      "const fs=require('fs');const p=process.argv[1];fs.writeFileSync(p,fs.readFileSync(p,'utf8').toUpperCase());fs.appendFileSync('seen.log','x\\n')",
      "src/a.ts",
    ]),
  ],
);

describe("resolved actions", () => {
  test("file action rewrites staged output through argv", async () => {
    const root = await project();
    const artifacts = [
      new GeneratedArtifact(
        "artifact:a",
        "src/a.ts",
        "write",
        "export const a = 1;\n",
        [],
      ),
      new GeneratedArtifact("artifact:b", "src/b.md", "write", "notes\n", []),
    ];
    const result = await applyFileActions(root, artifacts, [upper]);
    expect(result.failures).toEqual([]);
    expect(result.artifacts.map((item) => item.content)).toEqual([
      "EXPORT CONST A = 1;\n",
      "notes\n",
    ]);
    expect(await readFile(path.join(root, "seen.log"), "utf8")).toBe("x\n");
  });

  test("existing scaffold stays user owned", async () => {
    const root = await project();
    await mkdir(path.join(root, "src"));
    await writeFile(path.join(root, "src", "a.ts"), "mine\n");
    const scaffold = new GeneratedArtifact(
      "artifact:a",
      "src/a.ts",
      "write",
      "generated\n",
      [],
      "text",
      "scaffold",
    );
    const result = await applyFileActions(root, [scaffold], [upper]);
    expect(result.artifacts[0]?.content).toBe("generated\n");
    expect(await readFile(path.join(root, "src", "a.ts"), "utf8")).toBe(
      "mine\n",
    );
  });

  test("final action reports process failure", async () => {
    const root = await project();
    const action = new ResolvedAction(
      "check",
      "final",
      "app",
      ".",
      ["pack"],
      "node",
      [],
      [
        new ActionInvocation(
          ["node", "-e", "process.stderr.write('broken',()=>process.exit(3))"],
          null,
          true,
        ),
      ],
    );
    const events: string[] = [];
    const reporter: ActionReporter = {
      actionStarted(id) {
        events.push(`started:${id}`);
      },
      actionSucceeded(id) {
        events.push(`succeeded:${id}`);
      },
      actionFailed(id, exitCode, output) {
        events.push(`failed:${id}:${exitCode}:${output}`);
      },
    };
    const failures = await runFinalActions(root, [action], reporter);
    expect(
      failures.map((item) => [
        item.action.id,
        item.exitCode,
        item.invocation.optional,
      ]),
    ).toEqual([["check", 3, true]]);
    expect(events).toEqual(["started:check", "failed:check:3:broken"]);
  });
});
