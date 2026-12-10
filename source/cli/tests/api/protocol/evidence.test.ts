import { expect, test } from "bun:test";
import { parseGenerationEvidence } from "#root/src/api/protocol/parsers.js";

function trace(artifacts: unknown[], paths?: string[]) {
  return {
    version: "dryv.trace/v1alpha1",
    nodes: [],
    artifacts,
    semanticRecords: [],
    authoringProvenance: [],
    replay: [],
    metrics: [],
    valuesRedacted: true,
    ...(paths === undefined ? {} : { paths }),
  };
}

function evidence(inner: unknown) {
  return {
    version: "dryv.generation-evidence/v1alpha1",
    trace: inner,
    artifacts: [],
  };
}

const plain = {
  artifact: "a1",
  path: "out/a1.ts",
  nodeIds: [],
  requestedPaths: ["schema.name", "schema.properties"],
  materializedPaths: ["schema.name"],
  unmaterializedPaths: ["schema.properties"],
  context: [
    { path: "schema.name", provider: "semantic", provenance: "semantic" },
  ],
  determinants: [],
};

const compact = {
  ...plain,
  requestedPaths: [0, 1],
  materializedPaths: [0],
  unmaterializedPaths: [1],
  context: [{ path: 0, provider: "semantic", provenance: "semantic" }],
};

test("a trace with a path table expands to the same trace as the plain one", () => {
  const withTable = parseGenerationEvidence(
    evidence(trace([compact], ["schema.name", "schema.properties"])),
  );
  const without = parseGenerationEvidence(evidence(trace([plain])));
  expect(withTable?.trace.artifacts).toEqual(without?.trace.artifacts);
  expect(withTable?.trace.artifacts[0]?.requestedPaths).toEqual([
    "schema.name",
    "schema.properties",
  ]);
});

test("a position outside the path table is rejected", () => {
  expect(() =>
    parseGenerationEvidence(evidence(trace([compact], ["schema.name"]))),
  ).toThrow("position in generation trace.paths");
});
