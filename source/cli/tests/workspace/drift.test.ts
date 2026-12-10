import { expect, test } from "bun:test";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  buildDriftFacts,
  classifyDrift,
  currentDigest,
  generatedDigest,
} from "#root/src/workspace/drift.js";
import { contentDigest } from "#root/src/workspace/state.js";

test("classifies every B/C/D drift case exactly", () => {
  const baseline =
    "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
  const current =
    "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc";
  const desired =
    "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd";

  expect(classifyDrift(null, current, desired)).toBe("evidence-unavailable");
  expect(classifyDrift(baseline, baseline, baseline)).toBe("unchanged");
  expect(classifyDrift(baseline, current, baseline)).toBe("manual-drift-only");
  expect(classifyDrift(baseline, baseline, desired)).toBe(
    "generation-change-only",
  );
  expect(classifyDrift(baseline, desired, desired)).toBe(
    "already-matches-desired",
  );
  expect(classifyDrift(baseline, current, desired)).toBe(
    "manual-drift-and-generation-change",
  );
});

test("builds deterministic drift facts without mutating files", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-drift-"));
  try {
    await writeFile(path.join(root, "src.ts"), "current\n");
    const before = await readFile(path.join(root, "src.ts"), "utf8");
    const artifact = new GeneratedArtifact(
      "artifact:src",
      "src.ts",
      "write",
      "desired\n",
      [],
    );

    const facts = await buildDriftFacts(
      root,
      [artifact],
      new Map([["src.ts", contentDigest("baseline\n")]]),
    );

    expect(facts).toEqual([
      {
        path: "src.ts",
        artifact: "artifact:src",
        ownership: "managed",
        classification: "manual-drift-and-generation-change",
        currentDigest: contentDigest("current\n"),
        baselineDigest: contentDigest("baseline\n"),
        desiredDigest: contentDigest("desired\n"),
      },
    ]);
    expect(await readFile(path.join(root, "src.ts"), "utf8")).toBe(before);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("scaffolds are reported as project-owned instead of managed drift", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-drift-scaffold-"));
  try {
    await writeFile(path.join(root, "custom.ts"), "project-owned\n");
    const artifact = new GeneratedArtifact(
      "artifact:custom",
      "custom.ts",
      "write",
      "generated\n",
      [],
      "text",
      "scaffold",
    );

    const facts = await buildDriftFacts(root, [artifact], new Map());

    expect(facts[0]?.ownership).toBe("scaffold");
    expect(facts[0]?.classification).toBe("evidence-unavailable");
    expect(facts[0]?.baselineDigest).toBeNull();
    expect(facts[0]?.currentDigest).toBe(contentDigest("project-owned\n"));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("digests generated and current content with delete as missing", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-digest-"));
  try {
    await writeFile(path.join(root, "file.txt"), "hello\n");

    expect(generatedDigest({ action: "write", content: "hello\n" })).toBe(
      contentDigest("hello\n"),
    );
    expect(generatedDigest({ action: "delete", content: null })).toBe(
      "missing",
    );
    expect(await currentDigest(root, "file.txt")).toBe(
      contentDigest("hello\n"),
    );
    expect(await currentDigest(root, "missing.txt")).toBe("missing");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
