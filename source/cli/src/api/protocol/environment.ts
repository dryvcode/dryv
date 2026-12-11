import {
  type AuthoringExecutionPlanWire,
  ENGINE_CONTRACT_VERSION,
  type EnvironmentRequirementWire,
  type PrepareDiagnosticWire,
  type PrepareResultWire,
} from "#root/src/contracts/environment.js";

type UnknownObject = Record<string, unknown>;

function object(value: unknown, field: string): UnknownObject {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new TypeError(`${field} must be an object`);
  }
  return value as UnknownObject;
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
  return value;
}

function boolean(value: unknown, field: string): boolean {
  if (typeof value !== "boolean")
    throw new TypeError(`${field} must be boolean`);
  return value;
}

function stringOrNull(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  return text(value, field);
}

function parseDiagnostic(value: unknown): PrepareDiagnosticWire {
  const data = object(value, "prepare diagnostic");
  const severity = text(data.severity, "diagnostic.severity");
  if (severity !== "info" && severity !== "warning" && severity !== "error") {
    throw new TypeError("diagnostic.severity must be info, warning, or error");
  }
  return {
    severity,
    code: text(data.code, "diagnostic.code"),
    message: text(data.message, "diagnostic.message"),
    source: text(data.source, "diagnostic.source"),
  };
}

function baseRequirement(data: UnknownObject): {
  requirementId: string;
  reason: string;
  approvalRequired?: boolean;
} {
  const value: {
    requirementId: string;
    reason: string;
    approvalRequired?: boolean;
  } = {
    requirementId: text(data.requirementId, "requirement.requirementId"),
    reason: text(data.reason, "requirement.reason"),
  };
  if (data.approvalRequired !== undefined) {
    value.approvalRequired = boolean(
      data.approvalRequired,
      "requirement.approvalRequired",
    );
  }
  return value;
}

function parseRequirement(value: unknown): EnvironmentRequirementWire {
  const data = object(value, "environment requirement");
  const operation = text(data.operation, "requirement.operation");
  const base = baseRequirement(data);
  switch (operation) {
    case "resource.read": {
      const expected =
        data.expectedKind === undefined
          ? undefined
          : text(data.expectedKind, "expectedKind");
      if (
        expected !== undefined &&
        expected !== "text" &&
        expected !== "binary" &&
        expected !== "any"
      ) {
        throw new TypeError("expectedKind must be text, binary, or any");
      }
      const requirement = {
        ...base,
        operation,
        path: text(data.path, "path"),
      } satisfies Omit<
        Extract<EnvironmentRequirementWire, { operation: "resource.read" }>,
        "expectedKind"
      >;
      return expected === undefined
        ? requirement
        : { ...requirement, expectedKind: expected };
    }
    case "package.inspect":
    case "package.install": {
      const scope = text(data.scope, "scope");
      if (scope !== "project" && scope !== "dryv")
        throw new TypeError("scope must be project or dryv");
      return {
        ...base,
        operation,
        ecosystem: text(data.ecosystem, "ecosystem"),
        package: text(data.package, "package"),
        versionConstraint: text(data.versionConstraint, "versionConstraint"),
        scope,
        ...(data.workspace === undefined
          ? {}
          : { workspace: text(data.workspace, "workspace") }),
      };
    }
    case "executable.resolve":
    case "executable.version":
      return {
        ...base,
        operation,
        executable: text(data.executable, "executable"),
      };
    case "provider.ensure": {
      const kind = text(data.kind, "kind");
      if (kind !== "authoring-compiler" && kind !== "template-renderer") {
        throw new TypeError("provider kind is unsupported");
      }
      return {
        ...base,
        operation,
        kind,
        implementation: text(data.implementation, "implementation"),
        ecosystem: text(data.ecosystem, "ecosystem"),
        package: text(data.package, "package"),
        version: text(data.version, "version"),
        executable: text(data.executable, "executable"),
        authorVersion: stringOrNull(data.authorVersion, "authorVersion"),
        authorCompatibility: stringOrNull(
          data.authorCompatibility,
          "authorCompatibility",
        ),
      };
    }
    default:
      throw new TypeError(`unsupported environment requirement ${operation}`);
  }
}

function parseAuthoringPlan(value: unknown): AuthoringExecutionPlanWire {
  const data = object(value, "authoring execution plan");
  return {
    implementation: text(data.implementation, "authoring.implementation"),
    sourceBoundary: text(data.sourceBoundary, "authoring.sourceBoundary"),
    entrypoint: text(data.entrypoint, "authoring.entrypoint"),
    authorEcosystem: text(data.authorEcosystem, "authoring.authorEcosystem"),
    authorPackage: text(data.authorPackage, "authoring.authorPackage"),
    authorVersion: text(data.authorVersion, "authoring.authorVersion"),
    compilerEcosystem: text(
      data.compilerEcosystem,
      "authoring.compilerEcosystem",
    ),
    compilerPackage: text(data.compilerPackage, "authoring.compilerPackage"),
    compilerVersion: text(data.compilerVersion, "authoring.compilerVersion"),
    compilerExecutable: text(
      data.compilerExecutable,
      "authoring.compilerExecutable",
    ),
    authoringProtocolVersion: text(
      data.authoringProtocolVersion,
      "authoring.authoringProtocolVersion",
    ),
    runtimeIRVersion: text(data.runtimeIRVersion, "authoring.runtimeIRVersion"),
  };
}

export function parsePrepareResultText(raw: string): PrepareResultWire {
  let decoded: unknown;
  try {
    decoded = JSON.parse(raw) as unknown;
  } catch (error: unknown) {
    throw new TypeError(
      `prepare result returned invalid JSON: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
  const data = object(decoded, "prepare result");
  const contractVersion = text(data.contract_version, "contract_version");
  if (contractVersion !== ENGINE_CONTRACT_VERSION) {
    throw new TypeError(
      `unsupported engine contract version ${contractVersion}`,
    );
  }
  const state = text(data.state, "state");
  if (
    state !== "ready" &&
    state !== "needs_environment" &&
    state !== "blocked"
  ) {
    throw new TypeError(`unsupported prepare state ${state}`);
  }
  const requirements = data.requirements === undefined ? [] : data.requirements;
  if (!Array.isArray(requirements))
    throw new TypeError("requirements must be an array");
  const diagnostics = data.diagnostics === undefined ? [] : data.diagnostics;
  if (!Array.isArray(diagnostics))
    throw new TypeError("diagnostics must be an array");
  return {
    contract_version: ENGINE_CONTRACT_VERSION,
    request_id: text(data.request_id, "request_id"),
    state,
    requirements: requirements.map(parseRequirement),
    authoring:
      data.authoring === null || data.authoring === undefined
        ? null
        : parseAuthoringPlan(data.authoring),
    authoringSources: parseAuthoringSources(data.authoringSources),
    diagnostics: diagnostics.map(parseDiagnostic),
  };
}

function parseAuthoringSources(
  value: unknown,
): Readonly<Record<string, AuthoringExecutionPlanWire>> {
  if (value === undefined || value === null) return {};
  if (typeof value !== "object" || Array.isArray(value)) {
    throw new TypeError("authoringSources must be an object");
  }
  const sources: Record<string, AuthoringExecutionPlanWire> = {};
  for (const [name, plan] of Object.entries(value as Record<string, unknown>)) {
    sources[name] = parseAuthoringPlan(plan);
  }
  return sources;
}
