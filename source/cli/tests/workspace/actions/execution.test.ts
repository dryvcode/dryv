import { afterEach, describe, expect, test } from "bun:test";
import {
  mkdir,
  mkdtemp,
  readdir,
  readFile,
  rm,
  utimes,
  writeFile,
} from "node:fs/promises";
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

  test("two runs in one project do not delete each other's staged files", async () => {
    const root = await project();
    const run = (content: string) =>
      applyFileActions(
        root,
        [new GeneratedArtifact("artifact:a", "src/a.ts", "write", content, [])],
        [upper],
      );
    const [first, second] = await Promise.all([run("one\n"), run("two\n")]);
    expect(first.failures).toEqual([]);
    expect(second.failures).toEqual([]);
    expect(first.artifacts[0]?.content).toBe("ONE\n");
    expect(second.artifacts[0]?.content).toBe("TWO\n");
    expect(await readdir(path.join(root, "dryv")).catch(() => [])).toEqual([]);
  });

  test("a staging folder left by a crashed run is removed after a day", async () => {
    const root = await project();
    const stale = path.join(root, "dryv", "staging", "old-run");
    await mkdir(stale, { recursive: true });
    const old = new Date(Date.now() - 2 * 24 * 60 * 60 * 1000);
    await utimes(stale, old, old);
    await applyFileActions(
      root,
      [new GeneratedArtifact("artifact:a", "src/a.ts", "write", "x\n", [])],
      [upper],
    );
    expect(await readdir(path.join(root, "dryv")).catch(() => [])).toEqual([]);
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
