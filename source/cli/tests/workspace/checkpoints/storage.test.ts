import { expect, test } from "bun:test";
import {
  cp,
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
import {
  type ApprovedCheckpoint,
  checkpointDigest,
  checkpointRoot,
  parseCheckpointSettings,
  pruneCheckpointObjects,
  readCheckpointIndex,
  readCheckpointObject,
  writeApprovedCheckpoint,
  writeCheckpointObject,
} from "#root/src/workspace/checkpoints.js";
import { cleanStorage } from "#root/src/workspace/storage.js";

async function sandbox(run: (root: string) => Promise<void>) {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-checkpoint-"));
  const previous = process.env.DRYV_HOME;
  process.env.DRYV_HOME = path.join(root, "home");
  try {
    await run(root);
  } finally {
    if (previous === undefined) delete process.env.DRYV_HOME;
    else process.env.DRYV_HOME = previous;
    await rm(root, { recursive: true, force: true });
  }
}
function approved(digest: string): ApprovedCheckpoint {
  return {
    scope: "app:main:api",
    apps: ["api"],
    stores: [],
    packs: ["types"],
    sources: { main: digest },
    sourceFormats: { main: "json" },
    inputs: [{ path: "dryv.yaml", digest }],
    files: [
      { path: "src/types.ts", digest, generatedDigest: digest, pack: "types" },
    ],
    evidenceDigest: digest,
  };
}

test("repository checkpoint is portable, deduplicated and never deleted by clean", async () =>
  sandbox(async (root) => {
    const config = parseCheckpointSettings({ storage: "repository" });
    const directory = await checkpointRoot(root, config);
    const digest = await writeCheckpointObject(
      directory,
      "final formatted bytes\n",
    );
    await writeApprovedCheckpoint(directory, approved(digest));
    const before = await readFile(path.join(directory, "index.json"));
    await writeApprovedCheckpoint(directory, approved(digest));
    expect(await readFile(path.join(directory, "index.json"))).toEqual(before);
    expect(await readdir(path.join(directory, "objects"))).toHaveLength(1);
    await cleanStorage({ root, all: true });
    expect(Object.keys((await readCheckpointIndex(directory)).scopes)).toEqual([
      "app:main:api",
    ]);
    const clone = path.join(root, "clone");
    await mkdir(clone);
    await cp(path.join(root, "dryv"), path.join(clone, "dryv"), {
      recursive: true,
    });
    const relocated = await checkpointRoot(clone, config);
    expect(await readCheckpointObject(relocated, digest)).toEqual(
      Buffer.from("final formatted bytes\n"),
    );
    const unused = await writeCheckpointObject(relocated, "obsolete");
    expect(await pruneCheckpointObjects(relocated)).toBe(1);
    await expect(readCheckpointObject(relocated, unused)).rejects.toThrow();
    expect(
      checkpointDigest(await readCheckpointObject(relocated, digest)),
    ).toBe(digest);
  }));

test("corrupt objects, traversal, absolute paths and symlink roots are rejected", async () =>
  sandbox(async (root) => {
    for (const location of [
      "../escape",
      "/tmp/escape",
      "C:/escape",
      "dryv//checkpoint",
      "dryv/./checkpoint",
    ])
      expect(() =>
        parseCheckpointSettings({ storage: "repository", path: location }),
      ).toThrow();
    const directory = await checkpointRoot(
      root,
      parseCheckpointSettings({ storage: "repository" }),
    );
    const digest = await writeCheckpointObject(directory, "original");
    await writeFile(
      path.join(directory, "objects", `${digest.slice(7)}.gz`),
      "not gzip",
    );
    await expect(readCheckpointObject(directory, digest)).rejects.toThrow();
    await expect(
      writeApprovedCheckpoint(directory, approved(digest)),
    ).rejects.toThrow();
    expect(
      Object.keys((await readCheckpointIndex(directory)).scopes),
    ).toHaveLength(0);
    await symlink(directory, path.join(root, "linked"));
    await expect(
      checkpointRoot(
        root,
        parseCheckpointSettings({
          storage: "repository",
          path: "linked/checkpoints",
        }),
      ),
    ).rejects.toThrow("symbolic link");
  }));
