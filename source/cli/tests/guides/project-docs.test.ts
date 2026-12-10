import { expect, test } from "bun:test";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { findGuide, GUIDES } from "#root/src/guides/guides.js";
import {
  mergeAgents,
  writeProjectDocs,
} from "#root/src/guides/project-docs.js";

test("every guide topic resolves", () => {
  for (const guide of GUIDES) expect(findGuide(guide.topic)).toBe(guide);
  expect(findGuide("nope")).toBeUndefined();
});

test("AGENTS.md merge preserves user text and replaces the block in place", () => {
  const first = mergeAgents("# Mine\n\nkeep this\n");
  expect(first).toContain("keep this");
  expect(first).toContain("dryv:begin");
  const second = mergeAgents(first);
  expect(second).toBe(first);
  expect(second.match(/dryv:begin/g)?.length).toBe(1);
});

test("writeProjectDocs writes README and AGENTS.md idempotently", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-docs-"));
  await writeFile(path.join(root, "AGENTS.md"), "# Existing\n");
  await writeProjectDocs(root);
  await writeProjectDocs(root);
  const agents = await readFile(path.join(root, "AGENTS.md"), "utf8");
  expect(agents.startsWith("# Existing")).toBe(true);
  expect(agents.match(/dryv:begin/g)?.length).toBe(1);
  expect(
    await readFile(path.join(root, "dryv", "README.md"), "utf8"),
  ).toContain("dryv docs errors");
});
