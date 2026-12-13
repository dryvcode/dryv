import { expect, test } from "bun:test";

import {
  ArtifactChunk,
  ArtifactCompleted,
  ArtifactStarted,
  GenerationDiagnostic,
} from "#root/src/contracts/api.js";
import { Diagnostic } from "#root/src/contracts/foundation.js";
import { GenerationCollector } from "#root/src/workspace/artifacts.js";

test("the collector reports each completed artifact and the final count", () => {
  const seen: number[] = [];
  let finished = -1;
  const interrupts: number[] = [];
  const collector = new GenerationCollector({
    received: (count) => seen.push(count),
    interrupt: () => interrupts.push(seen.length),
    finished: (count) => {
      finished = count;
    },
  });
  for (const path of ["a.ts", "b.ts"]) {
    collector.accept(new ArtifactStarted("r", path, path, "write", []));
    collector.accept(new ArtifactChunk("r", path, "x", "text"));
    collector.accept(new ArtifactCompleted("r", path));
  }
  collector.accept(
    new GenerationDiagnostic(
      "r",
      new Diagnostic("warning", "test.warning", "warning", "pack"),
    ),
  );
  expect(interrupts).toEqual([2]);
  expect(seen).toEqual([1, 2]);
  expect(finished).toBe(-1);
  expect(collector.finish()).toHaveLength(2);
  expect(finished).toBe(2);
});

test("prefetched reads give the same changes as reading afterwards, and failures surface when asked", async () => {
  const { mkdtemp, mkdir, writeFile, symlink, rm } = await import(
    "node:fs/promises"
  );
  const { tmpdir } = await import("node:os");
  const path = await import("node:path");
  const { GeneratedArtifact } = await import(
    "#root/src/contracts/foundation.js"
  );
  const { CurrentContentPrefetch, inspectArtifactChanges } = await import(
    "#root/src/workspace/artifacts.js"
  );
  const root = await mkdtemp(path.join(tmpdir(), "dryv-prefetch-"));
  try {
    await mkdir(path.join(root, "src"));
    await writeFile(path.join(root, "src", "same.ts"), "same\n");
    await writeFile(path.join(root, "src", "old.ts"), "old\n");
    const artifacts = [
      new GeneratedArtifact("a", "src/same.ts", "write", "same\n", []),
      new GeneratedArtifact("b", "src/old.ts", "write", "new\n", []),
      new GeneratedArtifact("c", "src/fresh.ts", "write", "fresh\n", []),
    ];
    const prefetch = new CurrentContentPrefetch(root);
    for (const artifact of artifacts) prefetch.start(artifact);
    const early = await inspectArtifactChanges(root, artifacts, prefetch);
    const late = await inspectArtifactChanges(root, artifacts);
    expect(early.map((change) => change.kind)).toEqual([
      "unchanged",
      "modify",
      "create",
    ]);
    expect(late.map((change) => change.kind)).toEqual(
      early.map((change) => change.kind),
    );

    await symlink(
      path.join(root, "src", "old.ts"),
      path.join(root, "src", "link.ts"),
    );
    const linked = new GeneratedArtifact(
      "d",
      "src/link.ts",
      "write",
      "x\n",
      [],
    );
    const failing = new CurrentContentPrefetch(root);
    failing.start(linked);
    await expect(
      inspectArtifactChanges(root, [linked], failing),
    ).rejects.toThrow("symbolic link");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
