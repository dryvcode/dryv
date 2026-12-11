import { TESTS_ROOT } from "#root/tests/support/paths.ts";
import { expect, test } from "bun:test";
import path from "node:path";

import { loadDryvWorkspace } from "#root/src/workspace/loader.js";

test("canonical system acceptance fixture loads as a deterministic client workspace", async () => {
  const root = path.join(
    TESTS_ROOT,
    "fixtures",
    "projects",
    "canonical-system",
  );
  const snapshot = await loadDryvWorkspace(root);

  expect(snapshot.files.map((file) => file.path)).toEqual([
    "dryv.ir.yaml",
    "dryv.yaml",
    "packs/python-types/dryv.pack.yaml",
    "packs/python-types/templates/schema.py.j2",
    "packs/typescript-types/dryv.pack.yaml",
    "packs/typescript-types/templates/schema.ts.hbs",
  ]);
  expect(snapshot.skipped).toEqual([]);
  expect(snapshot.byteLength).toBeGreaterThan(0);
});
