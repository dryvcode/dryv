import { expect, test } from "bun:test";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  applyArtifactChanges,
  inspectArtifactChanges,
} from "#root/src/workspace/artifacts.js";

test("scaffolds are created when missing and never touched once they exist", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-scaffold-"));
  try {
    const scaffold = new GeneratedArtifact(
      "artifact:login-usecase",
      "login.usecase.ts",
      "write",
      "// generated\n",
      [],
      "text",
      "scaffold",
    );
    const managed = new GeneratedArtifact(
      "artifact:login-dto",
      "login.dto.ts",
      "write",
      "// dto\n",
      [],
      "text",
    );

    const first = await inspectArtifactChanges(root, [scaffold, managed]);
    expect(first.map((change) => change.kind)).toEqual(["create", "create"]);
    await applyArtifactChanges(root, first);

    await writeFile(path.join(root, "login.usecase.ts"), "// hand-written\n");
    await writeFile(path.join(root, "login.dto.ts"), "// edited\n");
    const second = await inspectArtifactChanges(root, [scaffold, managed]);
    expect(second.map((change) => change.kind)).toEqual(["skip", "modify"]);
    await applyArtifactChanges(root, second);

    expect(await readFile(path.join(root, "login.usecase.ts"), "utf8")).toBe(
      "// hand-written\n",
    );
    expect(await readFile(path.join(root, "login.dto.ts"), "utf8")).toBe(
      "// dto\n",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
