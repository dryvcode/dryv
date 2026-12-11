import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import { readProjectClientSettings } from "#root/shared/project-config.js";
import type { DryvApiClient } from "#root/src/api/client.js";
import type { EnvironmentRequirementWire } from "#root/src/contracts/environment.js";
import { LocalEnvironmentExecutor } from "#root/src/environment/local.js";
import { observeAuthoringEnvironment } from "#root/src/environment/prepare.js";
import { loadPackCatalog } from "#root/src/resources/catalog.js";
import { currentDigest } from "./drift.ts";
import { loadDryvWorkspace } from "./loader.ts";
import { readLastAppliedReceipt } from "./state.ts";
import { projectStatePath } from "./storage.ts";
import { workspaceTrustStatus } from "./trust.ts";

export type DoctorSeverity = "ok" | "warning" | "error";

export interface DoctorRemediation {
  readonly id: string;
  readonly command: readonly string[];
}

export interface DoctorIssue {
  readonly id: string;
  readonly severity: DoctorSeverity;
  readonly message: string;
  readonly remediation?: DoctorRemediation;
}

export interface DoctorReport {
  readonly version: "dryv.doctor/v1alpha1";
  readonly status: "ok" | "issues";
  readonly workspace: string;
  readonly issues: readonly DoctorIssue[];
}

async function exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

function issue(
  id: string,
  severity: DoctorSeverity,
  message: string,
  remediation?: DoctorRemediation,
): DoctorIssue {
  return remediation === undefined
    ? Object.freeze({ id, severity, message })
    : Object.freeze({ id, severity, message, remediation });
}

async function inspectUsage(
  root: string,
  issues: DoctorIssue[],
): Promise<boolean> {
  const usage = path.join(root, "dryv.yaml");
  if (!(await exists(usage))) {
    issues.push(
      issue("usage.missing", "error", "dryv.yaml is missing.", {
        id: "init",
        command: ["dryv", "init", "--root", root],
      }),
    );
    return false;
  }

  try {
    const parsed = YAML.parse(await readFile(usage, "utf8")) as unknown;
    if (
      typeof parsed !== "object" ||
      parsed === null ||
      Array.isArray(parsed)
    ) {
      throw new TypeError("dryv.yaml must contain a YAML object");
    }
    const document = parsed as Record<string, unknown>;
    readProjectClientSettings(root);
    if (document.version !== "dryv/v1alpha1") {
      issues.push(
        issue(
          "usage.version",
          "error",
          `dryv.yaml declares unsupported usage version ${String(document.version)}.`,
          { id: "configure", command: ["dryv", "configure", "--root", root] },
        ),
      );
      return false;
    }
    return true;
  } catch (error: unknown) {
    issues.push(
      issue(
        "usage.invalid",
        "error",
        error instanceof Error
          ? error.message
          : "dryv.yaml could not be parsed.",
        { id: "configure", command: ["dryv", "configure", "--root", root] },
      ),
    );
    return false;
  }
}

function requirementRemediation(
  root: string,
  requirement: EnvironmentRequirementWire,
): DoctorRemediation | undefined {
  if (
    requirement.operation === "package.install" ||
    requirement.operation === "provider.ensure"
  ) {
    return {
      id: `environment.${requirement.requirementId}`,
      command: ["dryv", "build", "--root", root],
    };
  }
  return undefined;
}

async function inspectPreparation(
  root: string,
  client: Pick<DryvApiClient, "prepare">,
  issues: DoctorIssue[],
): Promise<void> {
  try {
    const snapshot = await loadDryvWorkspace(root);
    const executor = new LocalEnvironmentExecutor({
      root: snapshot.root,
      approveMutation: async () => false,
    });
    const observed = await observeAuthoringEnvironment(
      client,
      snapshot,
      executor,
    );

    for (const diagnostic of observed.result.diagnostics) {
      if (diagnostic.severity === "info") continue;
      issues.push(
        issue(
          `prepare.${diagnostic.code}`,
          diagnostic.severity === "error" ? "error" : "warning",
          diagnostic.message,
        ),
      );
    }

    if (observed.inspectionFailure !== null) {
      issues.push(
        issue(
          `environment.${observed.pendingRequirement?.requirementId ?? "inspection"}`,
          "error",
          `${observed.inspectionFailure.operation} ${observed.inspectionFailure.status}: ${observed.inspectionFailure.message}`,
        ),
      );
      return;
    }

    if (observed.pendingRequirement !== null) {
      const requirement = observed.pendingRequirement;
      issues.push(
        issue(
          `environment.${requirement.requirementId}`,
          "warning",
          `${requirement.operation}: ${requirement.reason}`,
          requirementRemediation(root, requirement),
        ),
      );
    }
  } catch (error: unknown) {
    issues.push(
      issue(
        "prepare.failed",
        "error",
        error instanceof Error
          ? error.message
          : "Dryv environment preparation could not be inspected.",
      ),
    );
  }
}

async function inspectAppliedState(
  root: string,
  issues: DoctorIssue[],
): Promise<void> {
  const receiptPath = projectStatePath(root, "state", "last-applied.json");
  const legacyReceiptPath = path.join(
    root,
    ".dryv",
    "state",
    "last-applied.json",
  );
  if (!(await exists(receiptPath)) && !(await exists(legacyReceiptPath)))
    return;

  try {
    const receipt = await readLastAppliedReceipt(root);
    const drifted: string[] = [];
    for (const artifact of receipt.artifacts) {
      const actual = await currentDigest(root, artifact.path);
      if (actual !== artifact.appliedDigest) drifted.push(artifact.path);
    }
    if (drifted.length > 0) {
      const sample = drifted.slice(0, 3).join(", ");
      const omitted =
        drifted.length > 3 ? ` (+${drifted.length - 3} more)` : "";
      issues.push(
        issue(
          "generated.manual-drift",
          "warning",
          `${drifted.length} Dryv-managed file${drifted.length === 1 ? "" : "s"} differ from the last applied receipt: ${sample}${omitted}.`,
          { id: "status", command: ["dryv", "status", "--root", root] },
        ),
      );
    }
  } catch (error: unknown) {
    issues.push(
      issue(
        "generation-state.invalid",
        "warning",
        error instanceof Error
          ? error.message
          : "Dryv generation state could not be read.",
        { id: "status", command: ["dryv", "status", "--root", root] },
      ),
    );
  }
}

async function inspectApi(
  client: Pick<DryvApiClient, "info">,
  issues: DoctorIssue[],
): Promise<boolean> {
  try {
    const info = await client.info();
    const requiredOperations = [
      "prepare",
      "validate",
      "plan",
      "generate",
    ] as const;
    const missingOperations = requiredOperations.filter(
      (operation) => !info.engine.operations.includes(operation),
    );
    if (missingOperations.length > 0) {
      issues.push(
        issue(
          "api.engine-capabilities",
          "error",
          `Connected Dryv Engine is missing required operations: ${missingOperations.join(", ")}.`,
        ),
      );
    }

    if (info.templateServers.length === 0) {
      issues.push(
        issue(
          "templates.none",
          "warning",
          "No template servers are connected to the API.",
          { id: "server.info", command: ["dryv", "server", "info"] },
        ),
      );
      return true;
    }

    for (const server of info.templateServers) {
      if (!server.ready) {
        issues.push(
          issue(
            `templates.unready.${server.name}`,
            "warning",
            `Template Server ${server.name} ${server.version} is connected but not ready.`,
            { id: "server.info", command: ["dryv", "server", "info"] },
          ),
        );
      }
    }
    return true;
  } catch (error: unknown) {
    issues.push(
      issue(
        "api.unreachable",
        "error",
        error instanceof Error ? error.message : "Dryv API is unreachable.",
        { id: "server.info", command: ["dryv", "info"] },
      ),
    );
    return false;
  }
}

async function inspectPackCatalog(issues: DoctorIssue[]): Promise<void> {
  try {
    const catalog = await loadPackCatalog();
    if (catalog.length === 0) {
      issues.push(
        issue(
          "pack-catalog.empty",
          "warning",
          "No packs were found in the official pack catalog checkout.",
          { id: "pack.catalog", command: ["dryv", "pack", "validate"] },
        ),
      );
    }
  } catch (error: unknown) {
    issues.push(
      issue(
        "pack-catalog.unavailable",
        "warning",
        error instanceof Error
          ? error.message
          : "Official pack catalog checkout is unavailable.",
        { id: "pack.catalog", command: ["dryv", "pack", "validate"] },
      ),
    );
  }
}

export async function buildDoctorReport(
  root: string,
  client: Pick<DryvApiClient, "info" | "prepare">,
): Promise<DoctorReport> {
  const issues: DoctorIssue[] = [];

  const usageReady = await inspectUsage(root, issues);

  const trust = await workspaceTrustStatus(root);
  if (!trust.trusted) {
    issues.push(
      issue(
        "workspace.untrusted",
        "warning",
        "Workspace is not trusted for project-controlled Dryv execution.",
        { id: "trust", command: ["dryv", "trust", "--root", root] },
      ),
    );
  }

  await inspectAppliedState(root, issues);
  const apiReady = await inspectApi(client, issues);
  if (usageReady && apiReady) await inspectPreparation(root, client, issues);
  await inspectPackCatalog(issues);

  const ordered = Object.freeze(
    [...issues].sort((left, right) => left.id.localeCompare(right.id)),
  );
  return Object.freeze({
    version: "dryv.doctor/v1alpha1",
    status: ordered.length === 0 ? "ok" : "issues",
    workspace: trust.canonicalPath,
    issues: ordered,
  });
}
