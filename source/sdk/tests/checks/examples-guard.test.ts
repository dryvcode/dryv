import { TESTS_ROOT } from "#repo/source/sdk/tests/support/paths.ts";
import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  differences,
  exampleNames,
  snapshot,
  trackedOutput,
  typeTargets,
} from "#repo/source/sdk/checks/examples.ts";

test("reports generated and runtime files that were committed to examples", () => {
  expect(
    trackedOutput([
      "examples/todo/contracts/author.py",
      "examples/todo/_generated/api/models.py",
      "examples/store/data/store.db",
      "examples/packs/backend/templates/db/schema.sql.liquid",
    ]),
  ).toEqual([
    "examples/todo/_generated/api/models.py",
    "examples/store/data/store.db",
  ]);
});

test("typechecks handwritten folders that exist, never generated output", () => {
  const root = mkdtempSync(join(tmpdir(), "dryv-type-targets-"));
  try {
    for (const folder of [
      "examples/todo/contracts",
      "examples/todo/app",
      "examples/todo/_generated",
      "examples/todo/data",
      "examples/packs/backend/tests/fixture/contracts",
      "examples/packs/backend/tests/fixture/app",
    ])
      mkdirSync(join(root, folder), { recursive: true });
    writeFileSync(join(root, "examples/todo/dryv.yaml"), "");
    expect(typeTargets(root)).toEqual([
      { source: "examples/todo/contracts", example: "todo" },
      { source: "examples/todo/app", example: "todo" },
      { source: "examples/packs/backend/tests/fixture/contracts" },
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("a hand-edited, added or removed generated file is reported by name", () => {
  const root = mkdtempSync(join(tmpdir(), "dryv-snapshot-"));
  try {
    for (const copy of ["fresh", "edited"]) {
      mkdirSync(join(root, copy, "api/__pycache__"), { recursive: true });
      writeFileSync(join(root, copy, "api/models.py"), "x = 1\n");
      // Caches differ between runs and are not generated output.
      writeFileSync(join(root, copy, "api/__pycache__/models.pyc"), copy);
    }
    const fresh = snapshot(join(root, "fresh"));
    expect(differences(fresh, snapshot(join(root, "edited")))).toEqual([]);
    writeFileSync(join(root, "edited/api/models.py"), "x = 2\n");
    writeFileSync(join(root, "edited/api/extra.py"), "");
    expect(differences(fresh, snapshot(join(root, "edited")))).toEqual([
      "api/extra.py",
      "api/models.py",
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("verifies both runnable examples", () => {
  expect(exampleNames(join(TESTS_ROOT, "../../.."))).toEqual(["store", "todo"]);
});
