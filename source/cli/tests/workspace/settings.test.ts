import { afterEach, expect, test } from "bun:test";
import {
  mkdir,
  mkdtemp,
  readdir,
  readFile,
  rm,
  symlink,
  writeFile,
} from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import YAML from "yaml";
import {
  assertProjectResourceIncluded,
  parseProjectClientSettings,
  projectApiUrl,
  readProjectClientSettings,
} from "#root/shared/project-config.js";
import { writeProjectDocs } from "#root/src/guides/project-docs.js";
import { loadBootstrapWorkspace } from "#root/src/workspace/bootstrap.js";
import { applyConfigChange, planInit } from "#root/src/workspace/configure.js";
import { loadDryvWorkspace } from "#root/src/workspace/loader.js";
import { resolveApiUrl } from "#root/src/workspace/server.js";

const roots: string[] = [];
afterEach(async () => {
  await Promise.all(
    roots.splice(0).map((root) => rm(root, { recursive: true, force: true })),
  );
});
async function fixture(content = "version: dryv/v1alpha1\n"): Promise<string> {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-settings-"));
  roots.push(root);
  await writeFile(path.join(root, "dryv.yaml"), content);
  return root;
}

test("project endpoints are isolated and explicit hosted default still overrides", async () => {
  const first = await fixture("servers: {api: http://localhost:9101}\n");
  const second = await fixture("servers: {api: http://localhost:9102}\n");
  await writeFile(path.join(first, "dryv.server.yaml"), "invalid: [\n");
  expect(projectApiUrl(first, undefined, "https://hosted.test")).toBe(
    "http://localhost:9101",
  );
  expect(projectApiUrl(second, undefined, "https://hosted.test")).toBe(
    "http://localhost:9102",
  );
  expect(
    await resolveApiUrl(
      first,
      "https://hosted.test",
      "https://hosted.test",
      true,
    ),
  ).toEqual({ url: "https://hosted.test", source: "explicit" });
  expect(
    await resolveApiUrl(
      first,
      "https://hosted.test",
      "https://hosted.test",
      false,
    ),
  ).toMatchObject({ url: "http://localhost:9101", source: "project" });
});

test("custom lockfile and filtering use project settings and ignore legacy files", async () => {
  const root = await fixture(
    "workspace: {path: tooling/codegen}\nignore: [private/, '*.secret']\n",
  );
  await mkdir(path.join(root, "tooling/codegen"), { recursive: true });
  await mkdir(path.join(root, "private"));
  await writeFile(
    path.join(root, "tooling/codegen/dryv.lock.yaml"),
    "version: dryv.lock/v1alpha1\n",
  );
  await writeFile(path.join(root, "private/data.txt"), "private");
  await writeFile(path.join(root, "public.txt"), "public");
  await writeFile(path.join(root, ".dryvignore"), "public.txt\n");
  expect(
    (await loadBootstrapWorkspace(root)).files.map((file) => file.path),
  ).toEqual(["dryv.yaml", "tooling/codegen/dryv.lock.yaml"]);
  const snapshot = await loadDryvWorkspace(root);
  expect(snapshot.files.some((file) => file.path === "public.txt")).toBe(true);
  expect(snapshot.files.some((file) => file.path === "private/data.txt")).toBe(
    false,
  );
  expect(() => assertProjectResourceIncluded(root, "private/data.txt")).toThrow(
    "excluded by ignore",
  );
});

test("workspace rejects traversal and symlink ancestors", async () => {
  for (const value of [
    "../outside",
    "/absolute",
    "a//b",
    "C:/tools",
    "a\\b",
    ".",
  ])
    expect(() =>
      parseProjectClientSettings({ workspace: { path: value } }),
    ).toThrow("workspace.path");
  const root = await fixture("workspace: {path: tooling/codegen}\n");
  const outside = await fixture();
  await symlink(outside, path.join(root, "tooling"));
  expect(() => readProjectClientSettings(root)).toThrow("symlinks");
  await expect(writeProjectDocs(root)).rejects.toThrow("symlinks");
});

test("custom init and managed docs preserve authored content and seed portable skills", async () => {
  const root = await fixture();
  await rm(path.join(root, "dryv.yaml"));
  const change = await planInit({
    root,
    workspacePath: "tools/codegen",
    author: "typescript",
    authorPath: "src/contracts/index.ts",
    packSourcePath: "custom/packs",
    destination: "generated",
    packs: [],
  });
  await applyConfigChange(change);
  const usage = YAML.parse(
    await readFile(path.join(root, "dryv.yaml"), "utf8"),
  );
  expect(usage.destinations.ir.main.path).toBe("tools/codegen/ir");
  expect(usage.sources.authoring.main.path).toBe("src/contracts");
  await mkdir(path.join(root, "tools/codegen"), { recursive: true });
  await writeFile(
    path.join(root, "tools/codegen/README.md"),
    "# My authored guide\n",
  );
  await writeFile(
    path.join(root, "AGENTS.md"),
    "# Existing repository rules\n",
  );
  await writeProjectDocs(root);
  const first = await readFile(
    path.join(root, "tools/codegen/README.md"),
    "utf8",
  );
  await writeProjectDocs(root);
  expect(
    await readFile(path.join(root, "tools/codegen/README.md"), "utf8"),
  ).toBe(first);
  expect(first).toStartWith("# My authored guide");
  expect(first).toContain("src/contracts");
  expect(first).toContain("../../dryv.yaml");
  expect(await readFile(path.join(root, "AGENTS.md"), "utf8")).toContain(
    "tools/codegen/AGENTS.md",
  );
  expect(
    await readFile(
      path.join(root, "tools/codegen/agents/skills/dryv-project/SKILL.md"),
      "utf8",
    ),
  ).toContain("name: dryv-project");
  expect((await readdir(root)).sort()).toEqual([
    "AGENTS.md",
    "dryv.yaml",
    "tools",
  ]);
});
