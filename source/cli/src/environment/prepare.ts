import { randomUUID } from "node:crypto";

import type { DryvApiClient } from "#root/src/api/client.js";
import {
  ENGINE_CONTRACT_VERSION,
  type EnvironmentFailureWire,
  type EnvironmentReportWire,
  type EnvironmentRequirementWire,
  type ExecutableFactWire,
  type PackageFactWire,
  type PrepareProjectWire,
  type PrepareResultWire,
  type ProviderFactWire,
} from "#root/src/contracts/environment.js";
import type { WorkspaceSnapshot } from "#root/src/workspace/loader.js";
import type { LocalEnvironmentExecutor } from "./local.ts";

export interface PreparedAuthoring {
  readonly sessionId: string;
  readonly buildId: string;
  readonly result: PrepareResultWire;
}

function projectFromSnapshot(snapshot: WorkspaceSnapshot): PrepareProjectWire {
  return {
    entrypoint: "dryv.yaml",
    workspace: {
      files: snapshot.files.map((file) => ({
        kind: "text" as const,
        path: file.path,
        content: file.content,
      })),
    },
  };
}

function replacePackage(
  facts: readonly PackageFactWire[],
  next: PackageFactWire,
): PackageFactWire[] {
  return [
    ...facts.filter(
      (fact) =>
        !(
          fact.ecosystem === next.ecosystem &&
          fact.package === next.package &&
          fact.scope === next.scope &&
          fact.versionConstraint === next.versionConstraint
        ),
    ),
    next,
  ];
}

function replaceProvider(
  facts: readonly ProviderFactWire[],
  next: ProviderFactWire,
): ProviderFactWire[] {
  return [
    ...facts.filter(
      (fact) =>
        !(
          fact.kind === next.kind &&
          fact.implementation === next.implementation &&
          fact.version === next.version
        ),
    ),
    next,
  ];
}

function replaceExecutable(
  facts: readonly ExecutableFactWire[],
  next: ExecutableFactWire,
): ExecutableFactWire[] {
  return [...facts.filter((fact) => fact.executable !== next.executable), next];
}

export interface AuthoringEnvironmentObservation extends PreparedAuthoring {
  readonly pendingRequirement: EnvironmentRequirementWire | null;
  readonly inspectionFailure: EnvironmentFailureWire | null;
}

function observationSafe(requirement: EnvironmentRequirementWire): boolean {
  return (
    requirement.operation === "resource.read" ||
    requirement.operation === "package.inspect" ||
    requirement.operation === "executable.resolve" ||
    requirement.operation === "executable.version"
  );
}

function applyObservedExecution(
  project: PrepareProjectWire,
  environment: EnvironmentReportWire,
  execution: Awaited<ReturnType<LocalEnvironmentExecutor["execute"]>>,
): {
  readonly project: PrepareProjectWire;
  readonly environment: EnvironmentReportWire;
} {
  if (!execution.result) return { project, environment };
  const outcome = execution.result;
  if (outcome.operation === "resource.read") {
    if (outcome.resource.kind !== "text") {
      throw new Error(
        `prepare requested non-text resource ${outcome.resource.path}`,
      );
    }
    if (
      project.workspace.files.some(
        (file) => file.path === outcome.resource.path,
      )
    ) {
      throw new Error(
        `environment returned duplicate workspace resource ${outcome.resource.path}`,
      );
    }
    return {
      project: {
        ...project,
        workspace: { files: [...project.workspace.files, outcome.resource] },
      },
      environment,
    };
  }
  if (
    outcome.operation === "package.inspect" ||
    outcome.operation === "package.install"
  ) {
    return {
      project,
      environment: {
        ...environment,
        packages: replacePackage(environment.packages, outcome.fact),
      },
    };
  }
  if (outcome.operation === "provider.ensure") {
    return {
      project,
      environment: {
        ...environment,
        providers: replaceProvider(environment.providers, outcome.fact),
      },
    };
  }
  if (
    outcome.operation === "executable.resolve" ||
    outcome.operation === "executable.version"
  ) {
    return {
      project,
      environment: {
        ...environment,
        executables: replaceExecutable(environment.executables, outcome.fact),
      },
    };
  }
  throw new Error(
    `unsupported observed environment result ${outcome.operation}`,
  );
}

export async function observeAuthoringEnvironment(
  client: Pick<DryvApiClient, "prepare">,
  snapshot: WorkspaceSnapshot,
  executor: LocalEnvironmentExecutor,
  options: {
    readonly sessionId?: string;
    readonly buildId?: string;
    readonly maxSteps?: number;
  } = {},
): Promise<AuthoringEnvironmentObservation> {
  const sessionId = options.sessionId ?? `doctor-session-${randomUUID()}`;
  const buildId = options.buildId ?? `doctor-build-${randomUUID()}`;
  const requestId = `doctor-prepare-${randomUUID()}`;
  const maxSteps = options.maxSteps ?? 32;
  let project = projectFromSnapshot(snapshot);
  let environment: EnvironmentReportWire = {
    sessionId,
    buildId,
    capabilities: executor.capabilities,
    packages: [],
    executables: [],
    providers: [],
  };

  for (let step = 0; step < maxSteps; step += 1) {
    const result = await client.prepare({
      contract_version: ENGINE_CONTRACT_VERSION,
      operation: "prepare",
      request_id: requestId,
      project,
      environment,
    });

    if (result.state === "blocked" || result.state === "ready") {
      return {
        sessionId,
        buildId,
        result,
        pendingRequirement: null,
        inspectionFailure: null,
      };
    }
    if (result.requirements.length !== 1) {
      throw new Error(
        "environment preparation requires exactly one next requirement",
      );
    }

    const requirement = result.requirements[0];
    if (requirement === undefined) {
      throw new Error(
        "environment preparation did not provide the expected requirement",
      );
    }
    if (!observationSafe(requirement)) {
      return {
        sessionId,
        buildId,
        result,
        pendingRequirement: requirement,
        inspectionFailure: null,
      };
    }

    const execution = await executor.execute(requirement);
    if (execution.failure) {
      return {
        sessionId,
        buildId,
        result,
        pendingRequirement: requirement,
        inspectionFailure: execution.failure,
      };
    }
    const observed = applyObservedExecution(project, environment, execution);
    project = observed.project;
    environment = observed.environment;
  }

  throw new Error(`environment observation exceeded ${maxSteps} steps`);
}

export async function prepareAuthoringEnvironment(
  client: DryvApiClient,
  snapshot: WorkspaceSnapshot,
  executor: LocalEnvironmentExecutor,
  options: {
    readonly sessionId?: string;
    readonly buildId?: string;
    readonly maxSteps?: number;
  } = {},
): Promise<PreparedAuthoring> {
  const sessionId = options.sessionId ?? `session-${randomUUID()}`;
  const buildId = options.buildId ?? `build-${randomUUID()}`;
  const requestId = `prepare-${randomUUID()}`;
  const maxSteps = options.maxSteps ?? 32;
  let project = projectFromSnapshot(snapshot);
  let environment: EnvironmentReportWire = {
    sessionId,
    buildId,
    capabilities: executor.capabilities,
    packages: [],
    executables: [],
    providers: [],
  };

  for (let step = 0; step < maxSteps; step += 1) {
    const result = await client.prepare({
      contract_version: ENGINE_CONTRACT_VERSION,
      operation: "prepare",
      request_id: requestId,
      project,
      environment,
    });

    if (result.state === "blocked") {
      const detail = result.diagnostics
        .map((item) => `${item.code}: ${item.message}`)
        .join("\n");
      throw new Error(detail || "Dryv preparation was blocked");
    }
    if (result.state === "ready") {
      return { sessionId, buildId, result };
    }
    if (result.requirements.length !== 1) {
      throw new Error(
        "environment preparation requires exactly one next requirement",
      );
    }

    const requirement = result.requirements[0];
    if (requirement === undefined) {
      throw new Error(
        "environment preparation did not provide the expected requirement",
      );
    }
    const execution = await executor.execute(requirement);
    if (execution.failure) {
      throw new Error(
        `${execution.failure.operation} ${execution.failure.status}: ${execution.failure.message}`,
      );
    }
    if (!execution.result)
      throw new Error("environment executor returned no result");

    const outcome = execution.result;
    if (outcome.operation === "resource.read") {
      if (outcome.resource.kind !== "text") {
        throw new Error(
          `prepare requested non-text resource ${outcome.resource.path}`,
        );
      }
      if (
        project.workspace.files.some(
          (file) => file.path === outcome.resource.path,
        )
      ) {
        throw new Error(
          `environment returned duplicate workspace resource ${outcome.resource.path}`,
        );
      }
      project = {
        ...project,
        workspace: { files: [...project.workspace.files, outcome.resource] },
      };
    } else if (
      outcome.operation === "package.inspect" ||
      outcome.operation === "package.install"
    ) {
      environment = {
        ...environment,
        packages: replacePackage(environment.packages, outcome.fact),
      };
    } else if (outcome.operation === "provider.ensure") {
      environment = {
        ...environment,
        providers: replaceProvider(environment.providers, outcome.fact),
      };
    } else if (
      outcome.operation === "executable.resolve" ||
      outcome.operation === "executable.version"
    ) {
      environment = {
        ...environment,
        executables: replaceExecutable(environment.executables, outcome.fact),
      };
    }
  }

  throw new Error(`environment preparation exceeded ${maxSteps} steps`);
}
