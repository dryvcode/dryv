import { TESTS_ROOT } from "#root/tests/support/paths.ts";
import { describe, expect, test } from "bun:test";
import path from "node:path";
import {
  mkdir,
  mkdtemp,
  readFile,
  rm,
  symlink,
  writeFile,
} from "node:fs/promises";
import { tmpdir } from "node:os";

import { inspectEnvironment } from "#/execution/environment";
import { loadAuthorState } from "#/execution/loader";

describe("TypeScript entrypoint execution", () => {
  const fixtures = path.join(TESTS_ROOT, "fixtures");

  test("loads a valid default-exported authored app", async () => {
    const entrypoint = path.join(fixtures, "valid.ts");
    const report = await inspectEnvironment(entrypoint);
    expect(report.status).toBe("READY");
    expect((await loadAuthorState(entrypoint)).key).toBe("fixture");
  });

  test("rejects missing and invalid entrypoints", async () => {
    await expect(
      loadAuthorState(path.join(fixtures, "missing.ts")),
    ).rejects.toThrow("does not exist");
    await expect(
      loadAuthorState(path.join(fixtures, "invalid.ts")),
    ).rejects.toThrow("not a Dryv authored app");
  });

  test("reports module execution failures", async () => {
    await expect(
      loadAuthorState(path.join(fixtures, "throws.ts")),
    ).rejects.toThrow("fixture exploded");
  });
});

test.each([
  [false, false],
  [true, false],
  [true, true],
])(
  "inspection agrees with execution (hoisted=%s, symlink=%s)",
  async (hoisted, linked) => {
    const root = await mkdtemp(path.join(tmpdir(), "dryv-author-resolution-"));
    const linkDirectory = `${root}-link`;
    try {
      const project = path.join(root, "packages", "app");
      await mkdir(project, { recursive: true });
      await writeFile(
        path.join(project, "package.json"),
        JSON.stringify({ name: "fixture-app", type: "module" }),
      );
      const modules = path.join(
        hoisted ? root : project,
        "node_modules",
        "@dryvcode",
      );
      await mkdir(modules, { recursive: true });
      await symlink(
        path.resolve(TESTS_ROOT, "../../author"),
        path.join(modules, "author"),
        "dir",
      );
      const entrypoint = path.join(project, "author.ts");
      await writeFile(
        entrypoint,
        await readFile(path.join(TESTS_ROOT, "fixtures/valid.ts"), "utf8"),
      );
      const inspected = linked
        ? path.join(linkDirectory, "author.ts")
        : entrypoint;
      if (linked) {
        await mkdir(linkDirectory);
        await symlink(entrypoint, inspected, "file");
      }
      const report = await inspectEnvironment(inspected);
      expect(report.status).toBe("READY");
      expect(report.projectRoot).toBe(project);
      expect((await loadAuthorState(inspected)).key).toBe("fixture");
    } finally {
      await Promise.all(
        [root, linkDirectory].map((directory) =>
          rm(directory, { recursive: true, force: true }),
        ),
      );
    }
  },
);
