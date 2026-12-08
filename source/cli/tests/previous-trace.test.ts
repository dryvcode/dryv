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
