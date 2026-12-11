import { afterEach, expect, test } from "bun:test";
import { mkdtemp, readdir, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import ignore from "ignore";
import {
  type ConfigChange,
  planStagingIgnore,
} from "#root/src/workspace/configure.js";

interface InitResult {
  readonly result: { readonly gitignore?: ConfigChange | string };
}

const roots: string[] = [];
afterEach(async () => {
  await Promise.all(
    roots.splice(0).map((root) => rm(root, { recursive: true, force: true })),
  );
});
async function fixture(): Promise<string> {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-init-"));
  roots.push(root);
  return root;
}
async function init(root: string, ...args: string[]) {
  const child = Bun.spawn(
    [
      process.execPath,
      path.resolve(import.meta.dir, "../../bin/dryv.ts"),
      "init",
      "--root",
      root,
      "--no-docs",
      "--json",
      "--no-input",
      ...args,
    ],
    { stdout: "pipe", stderr: "pipe" },
  );
  const [stdout, stderr, code] = await Promise.all([
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
    child.exited,
  ]);
  return { code, stderr, result: JSON.parse(stdout) as InitResult };
}

test("init creates a staging ignore rule even without seeded docs", async () => {
  const root = await fixture();
  const run = await init(root, "--yes");
  expect(run.code, run.stderr).toBe(0);
  const rules = await readFile(path.join(root, ".gitignore"), "utf8");
  expect(rules).toBe("/dryv/staging/\n");
  const matcher = ignore().add(rules);
  expect(matcher.ignores("dryv/staging/run/source/file.ts")).toBe(true);
  expect(matcher.ignores("dryv/contracts/index.ts")).toBe(false);
  expect(run.result.result.gitignore).toBe(path.join(root, ".gitignore"));
});

test("init preserves existing rules and uses the configured workspace", async () => {
  const root = await fixture();
  const original = "node_modules/\r\n# keep this comment";
  await writeFile(path.join(root, ".gitignore"), original);
  const run = await init(root, "--yes", "--workspace-path", "tools/dryv");
  expect(run.code, run.stderr).toBe(0);
  expect(await readFile(path.join(root, ".gitignore"), "utf8")).toBe(
    `${original}\r\n/tools/dryv/staging/\r\n`,
  );
});

test("init leaves an existing staging rule unchanged", async () => {
  const root = await fixture();
  const original = "# project rules\n/dryv/staging/\nnode_modules/\n";
  await writeFile(path.join(root, ".gitignore"), original);
  expect((await init(root, "--yes")).code).toBe(0);
  expect(await readFile(path.join(root, ".gitignore"), "utf8")).toBe(original);
  expect(await planStagingIgnore(root, "dryv")).toBeUndefined();
});

test("init dry-run previews the ignore update without creating files", async () => {
  const root = await fixture();
  const run = await init(root, "--dry-run");
  expect(run.code, run.stderr).toBe(0);
  expect(run.result.result.gitignore).toMatchObject({
    content: "/dryv/staging/\n",
  });
  expect(await readdir(root)).toEqual([]);
});

test("init without approval and repeated init leave project files intact", async () => {
  const root = await fixture();
  const original = "node_modules/\n";
  await writeFile(path.join(root, ".gitignore"), original);
  expect((await init(root)).code).toBe(2);
  expect(await readdir(root)).toEqual([".gitignore"]);
  expect(await readFile(path.join(root, ".gitignore"), "utf8")).toBe(original);
  await writeFile(path.join(root, "dryv.yaml"), "existing project\n");
  expect((await init(root, "--yes")).code).toBe(3);
  expect(await readFile(path.join(root, ".gitignore"), "utf8")).toBe(original);
  expect(await readFile(path.join(root, "dryv.yaml"), "utf8")).toBe(
    "existing project\n",
  );
});

test("staging ignore rules treat special characters in workspace paths literally", async () => {
  const root = await fixture();
  const change = await planStagingIgnore(root, "tools/[dryv]");
  expect(change).toBeDefined();
  if (change === undefined) throw new Error("expected a staging ignore change");
  const matcher = ignore().add(change.content);
  expect(matcher.ignores("tools/[dryv]/staging/run/file.ts")).toBe(true);
  expect(matcher.ignores("tools/d/staging/run/file.ts")).toBe(false);
});
