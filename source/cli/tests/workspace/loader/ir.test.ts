import { afterEach, describe, expect, test } from "bun:test";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { loadWorkspace } from "#root/src/workspace/loader.js";

const roots: string[] = [];

afterEach(async () => {
  await Promise.all(
    roots
      .splice(0)
      .map(async (root) => await rm(root, { recursive: true, force: true })),
  );
});

describe("portable Runtime IR workspace resources", () => {
  test("uploads Runtime IR and local packs while keeping authoring and cache private", async () => {
    const root = await mkdtemp(path.join(tmpdir(), "dryv-ir-workspace-"));
    roots.push(root);

    await mkdir(path.join(root, ".dryv", "contracts"), { recursive: true });
    await mkdir(path.join(root, ".dryv", "packs"), { recursive: true });
    await mkdir(path.join(root, ".dryv", ".cache"), { recursive: true });
    await mkdir(path.join(root, ".dryv", "ir"), { recursive: true });
    await mkdir(path.join(root, ".dryv", "state"), { recursive: true });
    await mkdir(path.join(root, ".dryv", "plans", "plan-1"), {
      recursive: true,
    });
    await mkdir(path.join(root, ".dryv", "journal", "run-1"), {
      recursive: true,
    });
    await mkdir(path.join(root, ".dryv", "logs"), { recursive: true });
    await writeFile(path.join(root, "dryv.yaml"), "version: dryv/v1alpha1\n");
    await writeFile(
      path.join(root, ".dryv", "contracts", "index.ts"),
      "export {};\n",
    );
    await writeFile(path.join(root, ".dryv", "packs", "pack.yaml"), "pack\n");
    await writeFile(path.join(root, ".dryv", ".cache", "plan.json"), "{}\n");
    await writeFile(
      path.join(root, ".dryv", "state", "last-applied.json"),
      "{}\n",
    );
    await writeFile(
      path.join(root, ".dryv", "plans", "plan-1", "plan.json"),
      "{}\n",
    );
    await writeFile(
      path.join(root, ".dryv", "journal", "run-1", "journal.json"),
      "{}\n",
    );
    await writeFile(path.join(root, ".dryv", "logs", "run-1.log"), "log\n");
    await writeFile(
      path.join(root, ".dryv", "ir", "dryv.ir.yaml"),
      "version: dryv.ir/v1alpha1\n",
    );

    const snapshot = await loadWorkspace(root);
    const paths = snapshot.files.map((file) => file.path);

    expect(paths).toContain(".dryv/ir/dryv.ir.yaml");
    expect(paths).not.toContain(".dryv/contracts/index.ts");
    expect(paths).toContain(".dryv/packs/pack.yaml");
    expect(paths).not.toContain(".dryv/.cache/plan.json");
    expect(paths).not.toContain(".dryv/state/last-applied.json");
    expect(paths).not.toContain(".dryv/plans/plan-1/plan.json");
    expect(paths).not.toContain(".dryv/journal/run-1/journal.json");
    expect(paths).not.toContain(".dryv/logs/run-1.log");
  });
});
