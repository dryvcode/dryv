import { expect, test } from "bun:test";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import {
  ArtifactChunk,
  ArtifactCompleted,
  ArtifactStarted,
} from "#root/src/contracts/api.js";
import {
  applyArtifactChanges,
  GenerationCollector,
  inspectArtifactChanges,
} from "#root/src/workspace/artifacts.js";

test("binary generation chunks are decoded and written as bytes", async () => {
  const collector = new GenerationCollector();
  collector.accept(
    new ArtifactStarted(
      "generate-1",
      "artifact:value",
      "assets/value.bin",
      "write",
      [],
      "assets",
      "value",
      "asset",
      "binary",
    ),
  );
  collector.accept(
    new ArtifactChunk(
      "generate-1",
      "assets/value.bin",
      Buffer.from([0, 1, 2, 255]).toString("base64"),
      "base64",
    ),
  );
  collector.accept(new ArtifactCompleted("generate-1", "assets/value.bin"));

  const artifacts = collector.finish();
  expect(artifacts[0]?.kind).toBe("binary");
  expect(artifacts[0]?.id).toBe("artifact:value");
  expect(artifacts[0]?.pack).toBe("assets");
  expect(artifacts[0]?.artifact).toBe("value");
  expect(artifacts[0]?.role).toBe("asset");
  expect(Array.from(artifacts[0]?.content as Uint8Array)).toEqual([
    0, 1, 2, 255,
  ]);

  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-binary-artifact-"));
  try {
    const changes = await inspectArtifactChanges(root, artifacts);
    expect(changes[0]?.kind).toBe("create");
    await applyArtifactChanges(root, changes);
    expect(
      Array.from(await readFile(path.join(root, "assets", "value.bin"))),
    ).toEqual([0, 1, 2, 255]);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("empty binary artifacts remain binary without content chunks", () => {
  const collector = new GenerationCollector();
  collector.accept(
    new ArtifactStarted(
      "generate-1",
      "artifact:empty",
      "assets/empty.bin",
      "write",
      [],
      "assets",
      "empty",
      "asset",
      "binary",
    ),
  );
  collector.accept(new ArtifactCompleted("generate-1", "assets/empty.bin"));

  const artifact = collector.finish()[0];
  expect(artifact?.kind).toBe("binary");
  if (!artifact) throw new Error("expected binary artifact");
  expect((artifact.content as Uint8Array).byteLength).toBe(0);
});
