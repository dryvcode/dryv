import { expect, test } from "bun:test";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {
  GeneratedArtifact,
  VirtualFile,
} from "#root/src/contracts/foundation.js";
import {
  checkpointCommand,
  invalidateSuccessfulGeneration,
  recordSuccessfulGeneration,
} from "#root/src/workspace/checkpoint-generation.js";
import {
  checkpointRoot,
  parseCheckpointSettings,
  readCheckpointIndex,
  readCheckpointObject,
} from "#root/src/workspace/checkpoints.js";

const usage = `version: dryv/v1alpha1
sources:
  authoring:
    main: { type: typescript, path: contracts, entrypoint: index.ts }
  packs:
    local: { path: packs }
authoring: { source: { $ref: '#/sources/authoring/main' } }
applications:
  api:
    authoring: { $ref: '#/sources/authoring/main' }
    application: { $ref: '#/applications/api' }
    packs: [{ $ref: '#/packs/types' }]
packs:
  types: { source: { $ref: '#/sources/packs/local', path: types } }
checkpoints: { storage: repository }
`;

test("approval is explicit, stores final formatted bytes and refuses changed inputs or failed runs", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-approve-"));
  try {
    await mkdir(path.join(root, "contracts"));
    await mkdir(path.join(root, "src"));
    await writeFile(path.join(root, "dryv.yaml"), usage);
    await writeFile(path.join(root, "contracts/index.ts"), "contract source");
    await writeFile(path.join(root, "src/model.ts"), "const value = 1;\n");
    const artifacts = [
      new GeneratedArtifact(
        "model",
        "src/model.ts",
        "write",
        "const value=1",
        [],
        "text",
        "managed",
        "types",
      ),
    ];
    const run = {
      root,
      files: [
        new VirtualFile("dryv.yaml", usage),
        new VirtualFile("contracts/index.ts", "contract source"),
      ],
      artifacts,
      packs: ["types"],
      ir: {
        main: {
          content: '{"version":"dryv.ir/v1alpha1"}',
          format: "json" as const,
        },
      },
      selection: {
        apps: ["api"],
        packs: [],
        stores: [],
        with_dependencies: false,
      },
      evidence: JSON.stringify({
        version: "dryv.generation-evidence/v1alpha1",
        trace: { version: "dryv.trace/v1alpha1", valuesRedacted: true },
        artifacts: [],
      }),
    };
    await recordSuccessfulGeneration(run);
    const directory = await checkpointRoot(
      root,
      parseCheckpointSettings({ storage: "repository" }),
    );
    expect(
      Object.keys((await readCheckpointIndex(directory)).scopes),
    ).toHaveLength(0);
    await checkpointCommand(root, "approve", { apps: ["api"] });
    const approved = (await readCheckpointIndex(directory)).scopes[
      "app:main:api"
    ];
    if (approved === undefined)
      throw new Error("expected approved application checkpoint");
    const file = approved.files[0];
    if (file === undefined) throw new Error("expected approved file");
    expect(await readCheckpointObject(directory, file.digest)).toEqual(
      Buffer.from("const value = 1;\n"),
    );
    await writeFile(path.join(root, "contracts/index.ts"), "changed source");
    await expect(
      checkpointCommand(root, "approve", { apps: ["api"] }),
    ).rejects.toThrow("changed after successful generation");
    expect(await checkpointCommand(root, "status")).toMatchObject([
      { status: "stale", changed: ["contracts/index.ts"] },
    ]);
    await writeFile(path.join(root, "contracts/index.ts"), "contract source");
    await invalidateSuccessfulGeneration(root);
    await expect(
      checkpointCommand(root, "approve", { apps: ["api"] }),
    ).rejects.toThrow("no complete successful generation");
    expect(
      Object.keys((await readCheckpointIndex(directory)).scopes),
    ).toHaveLength(1);
    await expect(
      recordSuccessfulGeneration({ ...run, ir: {} }),
    ).rejects.toThrow("successful generation omitted Runtime IR source");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
