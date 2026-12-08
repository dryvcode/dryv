import { expect, test } from "bun:test";

import {
  ArtifactChunk,
  ArtifactCompleted,
  ArtifactStarted,
} from "#root/src/contracts/api.js";
import { GenerationCollector } from "#root/src/workspace/artifacts.js";

test("the collector reports each completed artifact and the final count", () => {
  const seen: number[] = [];
  let finished = -1;
  const collector = new GenerationCollector({
    received: (count) => seen.push(count),
    finished: (count) => {
      finished = count;
    },
  });
  for (const path of ["a.ts", "b.ts"]) {
    collector.accept(new ArtifactStarted("r", path, path, "write", []));
    collector.accept(new ArtifactChunk("r", path, "x", "text"));
    collector.accept(new ArtifactCompleted("r", path));
  }
  expect(seen).toEqual([1, 2]);
  expect(finished).toBe(-1);
  expect(collector.finish()).toHaveLength(2);
  expect(finished).toBe(2);
});
