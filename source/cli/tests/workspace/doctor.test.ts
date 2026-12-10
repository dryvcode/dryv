import { expect, test } from "bun:test";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import {
  ApiServerInfo,
  ApiTemplateServerInfo,
} from "#root/src/contracts/api.js";
import type { EnvironmentRequirementWire } from "#root/src/contracts/environment.js";
import {
  CONTRACT_VERSION,
  EngineCapabilities,
} from "#root/src/contracts/foundation.js";
import { buildDoctorReport } from "#root/src/workspace/doctor.js";
import {
  contentDigest,
  GENERATION_STATE_VERSION,
} from "#root/src/workspace/state.js";
import { trustWorkspace } from "#root/src/workspace/trust.js";

async function packCatalog(root: string): Promise<void> {
  const pack = path.join(root, "packs", "inject", "backend", "nestjs");
  await mkdir(pack, { recursive: true });
  await writeFile(
    path.join(pack, "dryv.pack.yaml"),
    `version: dryv.pack/v1alpha1
key: inject.backend.nestjs
info:
  title: NestJS Backend
  version: 0.1.0
  description: Test pack
  purpose: backend
  summary: Test
  languages: [typescript]
  frameworks: [nestjs]
  tags: [api]
`,
    "utf8",
  );
}

type TemplateMode = "ready" | "none" | "unready";

function fakeClient(
  templateMode: TemplateMode = "ready",
  missingGenerate = false,
  pendingRequirement: EnvironmentRequirementWire | null = null,
) {
  const engineOperations = missingGenerate
    ? (["prepare", "validate", "plan"] as const)
    : (["prepare", "validate", "plan", "generate"] as const);
  const templateServers =
    templateMode === "none"
      ? []
      : [
          new ApiTemplateServerInfo(
            "jinja",
            "0.0.0",
            "dryv.templates/v1alpha1",
            templateMode === "ready",
            "http://127.0.0.1:8765",
            "ws://127.0.0.1:8765/ws",
            "http://127.0.0.1:8765/session",
            ["render"],
          ),
        ];

  return {
    prepare: async (request: { readonly request_id: string }) => ({
      contract_version: CONTRACT_VERSION,
      request_id: request.request_id,
      state:
        pendingRequirement === null
          ? ("ready" as const)
          : ("needs_environment" as const),
      requirements: pendingRequirement === null ? [] : [pendingRequirement],
      authoring: null,
      diagnostics: [],
    }),
    info: async () =>
      new ApiServerInfo(
        "dryv-api",
        "0.0.0",
        ["prepare", "validate", "plan", "generate"],
        new EngineCapabilities(
          "0.0.0",
          engineOperations,
          CONTRACT_VERSION,
          [],
          ["text", "binary"],
          [],
          ["dryv.authoring/v1alpha1"],
          ["dryv.ir/v1alpha1"],
        ),
        undefined,
        undefined,
        "http://127.0.0.1:8750",
        templateServers,
      ),
  };
}

async function withDoctorEnvironment(
  prefix: string,
  run: (root: string) => Promise<void>,
): Promise<void> {
  const base = await mkdtemp(path.join(os.tmpdir(), prefix));
  const previous = process.env.DRYV_PACKS_REPO;
  const previousState = process.env.DRYV_STATE_HOME;
  try {
    process.env.DRYV_PACKS_REPO = base;
    process.env.DRYV_STATE_HOME = path.join(base, "state");
    await packCatalog(base);
    await run(base);
  } finally {
    if (previous === undefined) delete process.env.DRYV_PACKS_REPO;
    else process.env.DRYV_PACKS_REPO = previous;
    if (previousState === undefined) delete process.env.DRYV_STATE_HOME;
    else process.env.DRYV_STATE_HOME = previousState;
    await rm(base, { recursive: true, force: true });
  }
}

async function healthyUsage(root: string): Promise<void> {
  await writeFile(
    path.join(root, "dryv.yaml"),
    "version: dryv/v1alpha1\n",
    "utf8",
  );
  await trustWorkspace(root);
}

test("doctor reports missing usage and untrusted workspace with remediation commands", async () => {
  await withDoctorEnvironment("dryv-doctor-", async (base) => {
    const report = await buildDoctorReport(base, fakeClient());

    expect(report.status).toBe("issues");
    expect(report.issues.map((issue) => issue.id)).toContain("usage.missing");
    expect(report.issues.map((issue) => issue.id)).toContain(
      "workspace.untrusted",
    );
    expect(
      report.issues.find((issue) => issue.id === "usage.missing")?.remediation
        ?.command[1],
    ).toBe("init");
  });
});

test("doctor succeeds for trusted workspace with usage and connected templates", async () => {
  await withDoctorEnvironment("dryv-doctor-ok-", async (base) => {
    await healthyUsage(base);

    const report = await buildDoctorReport(base, fakeClient());
    expect(report.status).toBe("ok");
    expect(report.issues).toEqual([]);
  });
});

test("doctor reports malformed usage and unavailable engine/template capabilities", async () => {
  await withDoctorEnvironment("dryv-doctor-capabilities-", async (base) => {
    await writeFile(path.join(base, "dryv.yaml"), "version: [\n", "utf8");
    await trustWorkspace(base);

    const report = await buildDoctorReport(base, fakeClient("none", true));
    expect(report.issues.map((issue) => issue.id)).toContain("usage.invalid");
    expect(report.issues.map((issue) => issue.id)).toContain(
      "api.engine-capabilities",
    );
    expect(report.issues.map((issue) => issue.id)).toContain("templates.none");
  });
});

test("doctor reports connected template servers that are not ready", async () => {
  await withDoctorEnvironment("dryv-doctor-renderer-", async (base) => {
    await healthyUsage(base);

    const report = await buildDoctorReport(base, fakeClient("unready"));
    expect(report.issues.map((issue) => issue.id)).toContain(
      "templates.unready.jinja",
    );
  });
});

test("doctor reports manual drift from the last applied receipt", async () => {
  await withDoctorEnvironment("dryv-doctor-drift-", async (base) => {
    await healthyUsage(base);
    const generatedPath = "generated/user.ts";
    await mkdir(path.join(base, "generated"), { recursive: true });
    await writeFile(path.join(base, generatedPath), "changed\n", "utf8");
    await mkdir(path.join(base, ".dryv", "state"), { recursive: true });
    const baseline = contentDigest("original\n");
    await writeFile(
      path.join(base, ".dryv", "state", "last-applied.json"),
      `${JSON.stringify(
        {
          version: GENERATION_STATE_VERSION,
          runId: "run-1",
          appliedAt: "2026-10-05T00:00:00.000Z",
          evidence: null,
          artifacts: [
            {
              id: "artifact:user",
              path: generatedPath,
              action: "write",
              ownership: "managed",
              pack: "entities",
              artifact: "user",
              role: "entity",
              expectedCurrentDigest: "missing",
              appliedDigest: baseline,
            },
          ],
        },
        null,
        2,
      )}\n`,
      "utf8",
    );

    const report = await buildDoctorReport(base, fakeClient());
    const drift = report.issues.find(
      (issue) => issue.id === "generated.manual-drift",
    );
    expect(drift).toBeDefined();
    expect(drift?.remediation?.command.slice(0, 2)).toEqual(["dryv", "status"]);
  });
});

test("doctor reports API connectivity failures without throwing", async () => {
  await withDoctorEnvironment("dryv-doctor-api-", async (base) => {
    await healthyUsage(base);
    const report = await buildDoctorReport(base, {
      info: async () => {
        throw new Error("connection refused");
      },
      prepare: async (request: { readonly request_id: string }) => ({
        contract_version: CONTRACT_VERSION,
        request_id: request.request_id,
        state: "ready" as const,
        requirements: [],
        authoring: null,
        diagnostics: [],
      }),
    });

    expect(report.status).toBe("issues");
    expect(
      report.issues.find((issue) => issue.id === "api.unreachable")?.message,
    ).toContain("connection refused");
  });
});

test("doctor surfaces Engine environment requirements without executing them", async () => {
  await withDoctorEnvironment("dryv-doctor-env-", async (base) => {
    await healthyUsage(base);
    const requirement: EnvironmentRequirementWire = {
      operation: "package.install",
      requirementId: "author-sdk",
      reason: "Install the project author SDK.",
      approvalRequired: true,
      ecosystem: "npm",
      package: "@dryvcode/author",
      versionConstraint: ">=0.1.0,<0.2",
      scope: "project",
    };

    const report = await buildDoctorReport(
      base,
      fakeClient("ready", false, requirement),
    );
    const environment = report.issues.find(
      (issue) => issue.id === "environment.author-sdk",
    );
    expect(environment?.message).toContain("package.install");
    expect(environment?.remediation?.id).toBe("environment.author-sdk");
    expect(environment?.remediation?.command.slice(0, 2)).toEqual([
      "dryv",
      "build",
    ]);
  });
});
