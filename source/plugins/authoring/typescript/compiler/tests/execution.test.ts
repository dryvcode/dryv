import { describe, expect, test } from "bun:test";
import path from "node:path";

import { inspectEnvironment } from "#/execution/environment";
import { loadAuthorState } from "#/execution/loader";

describe("TypeScript entrypoint execution", () => {
  const fixtures = path.join(import.meta.dir, "fixtures");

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
