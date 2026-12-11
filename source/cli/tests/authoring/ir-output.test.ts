import { afterEach, expect, test } from "bun:test";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import {
  type RuntimeIrOutput,
  writeRuntimeIrBuild,
} from "#root/src/authoring/ir-output.js";

const roots: string[] = [];
const originalFetch = globalThis.fetch;

afterEach(async () => {
  globalThis.fetch = originalFetch;
  await Promise.all(
    roots
      .splice(0)
      .map(async (root) => await rm(root, { recursive: true, force: true })),
  );
});

test("Runtime IR export sends no credential header", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "dryv-ir-export-"));
  roots.push(root);
  const output: RuntimeIrOutput = {
    directory: root,
    name: "dryv.ir",
    formats: ["yaml"],
  };
  const captured: { requestedUrl: string; authorization: string | null } = {
    requestedUrl: "",
    authorization: null,
  };
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    captured.requestedUrl = String(input);
    captured.authorization = new Headers(init?.headers).get("Authorization");
    return new Response("version: dryv.ir/v1alpha1\n", { status: 200 });
  }) as typeof fetch;

  const written = await writeRuntimeIrBuild(
    "https://api.example.test",
    root,
    "session-1",
    "build-1",
    output,
  );

  expect(captured.authorization).toBeNull();
  expect(captured.requestedUrl).toBe(
    "https://api.example.test/v1/builds/session-1/build-1/ir.yaml",
  );
  expect(await readFile(path.join(root, "dryv.ir.yaml"), "utf8")).toBe(
    "version: dryv.ir/v1alpha1\n",
  );
  expect(written).toEqual([{ format: "yaml", path: "dryv.ir.yaml" }]);
});
