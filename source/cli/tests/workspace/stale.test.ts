import { expect, test } from "bun:test";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { ArtifactChange } from "#root/src/workspace/artifacts.js";
import { staleDeleteArtifacts } from "#root/src/workspace/stale.js";
import {
  buildLastAppliedReceipt,
  writeLastAppliedReceipt,
} from "#root/src/workspace/state.js";

function written(id: string, file: string, pack: string): GeneratedArtifact {
  return new GeneratedArtifact(
    id,
    file,
    "write",
    "x\n",
    [],
    "text",
    "managed",
    pack,
    id,
    "rendered",
  );
}

async function withRoot(run: (root: string) => Promise<void>): Promise<void> {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-stale-"));
  try {
    await run(root);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
}

test("a managed file the run no longer produces becomes a delete artifact", async () => {
  await withRoot(async (root) => {
    const before = [
      written("a", "src/a.ts", "dtos"),
      written("b", "src/b.ts", "dtos"),
    ];
    await writeLastAppliedReceipt(
      root,
      buildLastAppliedReceipt(
        "run-1",
        before.map((artifact) => new ArtifactChange("create", artifact)),
      ),
    );

    const stale = await staleDeleteArtifacts(root, [
      written("a", "src/a.ts", "dtos"),
    ]);

    expect(
      stale.map((artifact) => [artifact.path, artifact.action, artifact.pack]),
    ).toEqual([["src/b.ts", "delete", "dtos"]]);
  });
});

test("a pack that produced nothing in this run keeps its files", async () => {
  await withRoot(async (root) => {
    const before = [
      written("a", "src/a.ts", "dtos"),
      written("c", "src/c.ts", "types"),
    ];
    await writeLastAppliedReceipt(
      root,
      buildLastAppliedReceipt(
        "run-1",
        before.map((artifact) => new ArtifactChange("create", artifact)),
      ),
    );

    expect(
      await staleDeleteArtifacts(root, [written("a", "src/a.ts", "dtos")]),
    ).toEqual([]);
  });
});

test("already deleted files are not deleted again and no receipt means nothing is stale", async () => {
  await withRoot(async (root) => {
    expect(
      await staleDeleteArtifacts(root, [written("a", "src/a.ts", "dtos")]),
    ).toEqual([]);
    const gone = new GeneratedArtifact(
      "b",
      "src/b.ts",
      "delete",
      null,
      [],
      "delete",
      "managed",
      "dtos",
      "b",
      "rendered",
    );
    await writeLastAppliedReceipt(
      root,
      buildLastAppliedReceipt("run-1", [
        new ArtifactChange("delete", gone, "x\n"),
      ]),
    );
    expect(
      await staleDeleteArtifacts(root, [written("a", "src/a.ts", "dtos")]),
    ).toEqual([]);
  });
});
