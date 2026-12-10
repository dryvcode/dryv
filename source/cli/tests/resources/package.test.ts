import { expect, test } from "bun:test";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import { packageDirectory } from "#root/src/environment/local.js";

function project(): string {
  const root = mkdtempSync(path.join(os.tmpdir(), "pkgdir-"));
  writeFileSync(path.join(root, "package.json"), "{}");
  mkdirSync(path.join(root, "contracts", "api"), { recursive: true });
  return root;
}

test("a package is installed in the nearest package directory of the authoring source", async () => {
  const root = project();
  writeFileSync(path.join(root, "contracts", "package.json"), "{}");
  expect(await packageDirectory(root, "npm", "contracts/api")).toBe(
    path.join(root, "contracts"),
  );
});

test("without a package of its own the authoring source falls back to the project root", async () => {
  const root = project();
  expect(await packageDirectory(root, "npm", "contracts/api")).toBe(root);
  expect(await packageDirectory(root, "npm", undefined)).toBe(root);
});

test("a workspace outside the project, or an unknown ecosystem, uses the project root", async () => {
  const root = project();
  expect(await packageDirectory(root, "npm", "../elsewhere")).toBe(root);
  expect(await packageDirectory(root, "gem", "contracts")).toBe(root);
});
