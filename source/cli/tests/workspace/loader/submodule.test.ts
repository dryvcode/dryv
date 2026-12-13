import { afterEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

import { loadWorkspace } from "#root/src/workspace/loader.js";
import { temporaryDirectories } from "#root/tests/support/workspace.ts";

const directories = temporaryDirectories();
afterEach(() => directories.cleanup());

function git(cwd: string, ...args: string[]): void {
  execFileSync(
    "git",
    ["-c", "user.name=test", "-c", "user.email=test@example.invalid", ...args],
    { cwd, stdio: "ignore" },
  );
}

test("declared local packs inside a submodule are loaded, and nothing else from it", async () => {
  const root = directories.create();
  const vendor = path.join(root, "vendor/tool");
  mkdirSync(path.join(vendor, "packs/types"), { recursive: true });
  writeFileSync(
    path.join(vendor, "packs/types/dryv.pack.yaml"),
    "key: types\n",
  );
  writeFileSync(path.join(vendor, "other.txt"), "not a pack\n");
  writeFileSync(path.join(vendor, ".gitignore"), "ignored.txt\n");
  writeFileSync(path.join(vendor, "packs/ignored.txt"), "excluded\n");
  git(vendor, "init", "-q");
  git(vendor, "add", "-A");
  git(vendor, "commit", "-qm", "packs");
  writeFileSync(
    path.join(root, "dryv.yaml"),
    "sources:\n  packs:\n    official: { path: vendor/tool/packs }\n",
  );
  git(root, "init", "-q");
  git(root, "add", "-A");

  const snapshot = await loadWorkspace(root);

  expect(snapshot.files.map((file) => file.path)).toEqual([
    "dryv.yaml",
    "vendor/tool/packs/types/dryv.pack.yaml",
  ]);
});
