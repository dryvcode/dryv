import { expect, test } from "bun:test";
import { slimPreviousTrace } from "#root/src/api/protocol/previous-trace.js";
import {
  ArtifactGenerationTrace,
  ContextValueTrace,
  DeterminantFingerprint,
  GenerationTrace,
} from "#root/src/contracts/api.js";

const digest = `sha256:${"a".repeat(64)}`;

test("the previous trace keeps what change analysis reads and drops context paths", () => {
  const artifact = new ArtifactGenerationTrace(
    "artifact-1",
    "out/a.ts",
    ["node-1"],
    ["schema.name", "schema.properties"],
    ["schema.name"],
    ["schema.properties"],
    [
      new ContextValueTrace("schema.name", "semantic", "semantic", [
        "#/schemas/User",
      ]),
      new ContextValueTrace("schema.properties", "semantic", "semantic"),
    ],
    [new DeterminantFingerprint("pack", "demo", digest)],
    "source-1",
  );
  const trace = new GenerationTrace(
    "dryv.trace/v1alpha1",
    [],
    [artifact],
    [],
    [],
    [],
    [],
    true,
  );

  const slim = slimPreviousTrace(trace).artifacts[0];
  expect(slim?.artifact).toBe("artifact-1");
  expect(slim?.path).toBe("out/a.ts");
  expect(slim?.source).toBe("source-1");
  expect(slim?.determinants).toEqual(artifact.determinants);
  expect(slim?.requestedPaths).toEqual([]);
  expect(slim?.materializedPaths).toEqual([]);
  expect(slim?.unmaterializedPaths).toEqual([]);
  expect(slim?.context.map((value) => value.path)).toEqual(["schema.name"]);
  expect(slim?.context[0]?.semanticRefs).toEqual(["#/schemas/User"]);
});

test("saved generation evidence restores trace contracts across processes", async () => {
  const {
    buildEvidenceSnapshot,
    buildLastAppliedReceipt,
    writeLastAppliedReceipt,
    readLastAppliedReceipt,
  } = await import("#root/src/workspace/state.js");
  const { GenerationEvidence } = await import("#root/src/contracts/api.js");
  const evidence = new GenerationEvidence(
    "dryv.generation-evidence/v1alpha1",
    new GenerationTrace(
      "dryv.trace/v1alpha1",
      [],
      [
        new ArtifactGenerationTrace(
          "artifact-1",
          "out/a.ts",
          [],
          [],
          [],
          [],
          [
            new ContextValueTrace("schema.name", "semantic", "semantic", [
              "#/schemas/User",
            ]),
          ],
        ),
      ],
      [],
      [],
      [],
      [],
      true,
    ),
    [],
  );
  const receipt = buildLastAppliedReceipt(
    "run-1",
    [],
    buildEvidenceSnapshot("run-1", [], 0, evidence),
  );
  const { mkdtemp, rm } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { cleanStorage } = await import("#root/src/workspace/storage.js");
  const root = await mkdtemp(join(tmpdir(), "dryv-evidence-roundtrip-"));
  try {
    await writeLastAppliedReceipt(root, receipt);
    const restored = await readLastAppliedReceipt(root);
    const trace = restored.evidence?.evidence?.trace;
    expect(trace).toBeInstanceOf(GenerationTrace);
    if (!trace) throw new Error("evidence missing");
    expect(() => slimPreviousTrace(trace)).not.toThrow();
  } finally {
    await cleanStorage({ root, all: true });
    await rm(root, { recursive: true, force: true });
  }
});
