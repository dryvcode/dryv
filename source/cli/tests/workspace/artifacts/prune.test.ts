import { expect, test } from "bun:test";
import { mkdir, mkdtemp, readdir, rm, stat, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  applyArtifactChanges,
  inspectArtifactChanges,
} from "#root/src/workspace/artifacts.js";

function deletion(file: string): GeneratedArtifact {
  return new GeneratedArtifact(
    `d:${file}`,
    file,
    "delete",
    null,
    [],
    "delete",
    "managed",
    "pack",
    "a",
    "r",
  );
}

async function exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

test("deleting the last file of a folder removes the folders it emptied, up to the project root", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-prune-"));
  try {
    await mkdir(path.join(root, "src", "a", "b"), { recursive: true });
    await mkdir(path.join(root, "src", "keep"), { recursive: true });
    await writeFile(path.join(root, "src", "a", "b", "x.ts"), "x\n");
    await writeFile(path.join(root, "src", "keep", "y.ts"), "y\n");

    await applyArtifactChanges(
      root,
      await inspectArtifactChanges(root, [deletion("src/a/b/x.ts")]),
    );

    expect(await exists(path.join(root, "src", "a"))).toBe(false);
    expect(await exists(path.join(root, "src", "keep", "y.ts"))).toBe(true);
    expect(await exists(path.join(root, "src"))).toBe(true);
    expect(await readdir(root)).toEqual(["src"]);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("a folder that still holds a file is kept", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-prune-"));
  try {
    await mkdir(path.join(root, "src", "a"), { recursive: true });
    await writeFile(path.join(root, "src", "a", "x.ts"), "x\n");
    await writeFile(path.join(root, "src", "a", "z.ts"), "z\n");

    await applyArtifactChanges(
      root,
      await inspectArtifactChanges(root, [deletion("src/a/x.ts")]),
    );

    expect(await exists(path.join(root, "src", "a", "z.ts"))).toBe(true);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
