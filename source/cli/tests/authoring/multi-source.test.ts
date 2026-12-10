import { afterEach, expect, test } from "bun:test";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { DryvApiClient } from "#root/src/api/client.js";
import { parsePrepareResultText } from "#root/src/api/protocol/environment.js";
import { runtimeIrOutputsForSources } from "#root/src/authoring/ir-output.js";
import type { AuthoringExecutionPlanWire } from "#root/src/contracts/environment.js";
import { EngineRequest } from "#root/src/contracts/foundation.js";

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

function plan(entrypoint: string): AuthoringExecutionPlanWire {
  return {
    implementation: "dryv.typescript",
    sourceBoundary: "dryv/contracts",
    entrypoint,
    authorEcosystem: "npm",
    authorPackage: "@dryv/author",
    authorVersion: "0.4.1",
    compilerEcosystem: "npm",
    compilerPackage: "@dryv/compiler",
    compilerVersion: "0.4.1",
    compilerExecutable: "/providers/dryv-ts",
    authoringProtocolVersion: "dryv.authoring/v1alpha1",
    runtimeIRVersion: "dryv.ir/v1alpha1",
  };
}

test("prepare parser reads per-source authoring plans", () => {
  const result = parsePrepareResultText(
    JSON.stringify({
      contract_version: "dryv.engine/v1alpha1",
      request_id: "prepare-1",
      state: "ready",
      requirements: [],
      authoring: plan("apps/main/index.ts"),
      authoringSources: { database: plan("apps/database/index.ts") },
      diagnostics: [],
    }),
  );

  expect(result.authoring?.entrypoint).toBe("apps/main/index.ts");
  expect(result.authoringSources?.database?.entrypoint).toBe(
    "apps/database/index.ts",
  );
});

test("IR destinations bound to authoring sources become per-source outputs", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "dryv-multi-ir-"));
  roots.push(root);
  await writeFile(
    path.join(root, "dryv.yaml"),
    `version: dryv/v1alpha1
sources:
  authoring:
    model: { type: typescript, path: dryv/contracts, entrypoint: apps/main/index.ts }
    database: { type: typescript, path: dryv/contracts, entrypoint: apps/database/index.ts }
destinations:
  ir:
    main:
      path: .dryv/ir
    database-ir:
      path: state/ir
      name: database.ir
      formats: [json]
      authoring: { $ref: '#/sources/authoring/database' }
  output:
    path: src/generated
authoring:
  source: { $ref: '#/sources/authoring/model' }
`,
  );

  const outputs = await runtimeIrOutputsForSources(root);

  expect(Object.keys(outputs)).toEqual(["database"]);
  expect(outputs.database?.directory).toBe(path.join(root, "state/ir"));
  expect(outputs.database?.name).toBe("database.ir");
  expect(outputs.database?.formats).toEqual(["json"]);
});

test("validate addresses additional authored source builds in the query", async () => {
  const captured: string[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    captured.push(String(input));
    return Response.json({
      contract_version: "dryv.engine/v1alpha1",
      request_id: "req-1",
      valid: true,
      diagnostics: [],
    });
  }) as typeof fetch;

  const client = new DryvApiClient("https://api.example.test");
  const result = await client.validate(
    new EngineRequest("req-1", []),
    { sessionId: "session-1", buildId: "build-1" },
    [{ source: "database", buildId: "build-2" }],
  );

  expect(result.valid).toBe(true);
  expect(captured[0]).toBe(
    "https://api.example.test/v1/builds/session-1/build-1/validate?source=database%3Abuild-2",
  );
});
