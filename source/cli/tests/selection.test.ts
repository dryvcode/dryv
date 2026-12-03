import { expect, test } from "bun:test";
import { VirtualFile } from "#root/src/contracts/foundation.js";
import { WorkspaceSnapshot } from "#root/src/workspace/loader.js";
import { withBuildSelection } from "#root/src/workspace/selection.js";

test("per-run selectors are encoded in the virtual usage without editing source config", () => {
  const original = new WorkspaceSnapshot(
    "/project",
    [
      new VirtualFile(
        "dryv.yaml",
        "version: dryv/v1alpha1\nbuild: {cache: reuse}\n",
      ),
    ],
    "filesystem",
    [],
    0,
  );
  const selected = withBuildSelection(original, {
    apps: ["api"],
    packs: ["dtos"],
    stores: [],
    with_dependencies: false,
  });
  expect(Bun.YAML.parse(selected.files[0]!.content)).toMatchObject({
    build: { cache: "reuse", selection: { apps: ["api"], packs: ["dtos"] } },
  });
  expect(original.files[0]!.content).not.toContain("selection");
  expect(
    withBuildSelection(original, {
      apps: [],
      packs: [],
      stores: [],
      with_dependencies: false,
    }),
  ).toBe(original);
});
