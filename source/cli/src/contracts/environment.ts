export const ENGINE_CONTRACT_VERSION = "dryv.engine/v1alpha1" as const;
export const ENVIRONMENT_PROTOCOL_VERSION =
  "dryv.environment/v1alpha1" as const;

export type EnvironmentOperation =
  | "resource.read"
  | "resource.stat"
  | "resource.list"
  | "package.inspect"
  | "package.install"
  | "executable.resolve"
  | "executable.version"
  | "provider.ensure"
  | "process.spawn"
  | "process.cancel"
  | "archive.pack"
  | "archive.unpack"
  | "workspace.apply"
  | "user.approval";

export interface EnvironmentCapabilitiesWire {
  readonly protocolVersion: typeof ENVIRONMENT_PROTOCOL_VERSION;
  readonly operations: readonly EnvironmentOperation[];
}

export interface PackageFactWire {
  readonly ecosystem: string;
  readonly package: string;
  readonly scope: "project" | "dryv";
  readonly installed: boolean;
  readonly version?: string | null;
  readonly versionConstraint?: string | null;
  readonly satisfiesConstraint?: boolean | null;
}

export interface ExecutableFactWire {
  readonly executable: string;
  readonly resolvedPath?: string | null;
  readonly version?: string | null;
}

export interface ProviderFactWire {
  readonly kind: "authoring-compiler" | "template-renderer";
  readonly implementation: string;
  readonly version: string;
  /** Resolved executable path returned by the client environment. */
  readonly executable: string;
  readonly ready: boolean;
  readonly authorVersion?: string | null;
  readonly authorCompatibility?: string | null;
  readonly authorCompatible?: boolean | null;
}

export interface EnvironmentReportWire {
  readonly sessionId: string;
  readonly buildId: string;
  readonly capabilities: EnvironmentCapabilitiesWire;
  readonly packages: readonly PackageFactWire[];
  readonly executables: readonly ExecutableFactWire[];
  readonly providers: readonly ProviderFactWire[];
}

export interface TextResourceWire {
  readonly kind: "text";
  readonly path: string;
  readonly content: string;
}

export interface BinaryResourceWire {
  readonly kind: "binary";
  readonly path: string;
  readonly content: string;
  readonly encoding: "base64";
}

export type EnvironmentResourceWire = TextResourceWire | BinaryResourceWire;

interface RequirementBase {
  readonly requirementId: string;
  readonly reason: string;
  readonly approvalRequired?: boolean;
}

export interface ResourceReadRequirement extends RequirementBase {
  readonly operation: "resource.read";
  readonly path: string;
  readonly expectedKind?: "text" | "binary" | "any";
}

export interface PackageInspectRequirement extends RequirementBase {
  readonly operation: "package.inspect";
  readonly ecosystem: string;
  readonly package: string;
  readonly versionConstraint: string;
  readonly scope: "project" | "dryv";
  /** Project-relative directory the package belongs to (an authoring source's directory). */
  readonly workspace?: string;
}

export interface PackageInstallRequirement extends RequirementBase {
  readonly operation: "package.install";
  readonly ecosystem: string;
  readonly package: string;
  readonly versionConstraint: string;
  readonly scope: "project" | "dryv";
  /** Project-relative directory the package belongs to (an authoring source's directory). */
  readonly workspace?: string;
}

export interface ExecutableResolveRequirement extends RequirementBase {
  readonly operation: "executable.resolve";
  readonly executable: string;
}

export interface ExecutableVersionRequirement extends RequirementBase {
  readonly operation: "executable.version";
  readonly executable: string;
}

export interface ProviderEnsureRequirement extends RequirementBase {
  readonly operation: "provider.ensure";
  readonly kind: "authoring-compiler" | "template-renderer";
  readonly implementation: string;
  readonly ecosystem: string;
  readonly package: string;
  readonly version: string;
  readonly executable: string;
  readonly authorVersion?: string | null;
  readonly authorCompatibility?: string | null;
}

export type EnvironmentRequirementWire =
  | ResourceReadRequirement
  | PackageInspectRequirement
  | PackageInstallRequirement
  | ExecutableResolveRequirement
  | ExecutableVersionRequirement
  | ProviderEnsureRequirement;

export interface AuthoringExecutionPlanWire {
  readonly implementation: string;
  readonly sourceBoundary: string;
  readonly entrypoint: string;
  readonly authorEcosystem: string;
  readonly authorPackage: string;
  readonly authorVersion: string;
  readonly compilerEcosystem: string;
  readonly compilerPackage: string;
  readonly compilerVersion: string;
  readonly compilerExecutable: string;
  readonly authoringProtocolVersion: string;
  readonly runtimeIRVersion: string;
}

export interface PrepareDiagnosticWire {
  readonly severity: "info" | "warning" | "error";
  readonly code: string;
  readonly message: string;
  readonly source: string;
}

export interface PrepareProjectWire {
  readonly entrypoint: string;
  readonly workspace: {
    readonly files: readonly {
      readonly kind: "text";
      readonly path: string;
      readonly content: string;
    }[];
  };
}

export interface PrepareRequestWire {
  readonly contract_version: typeof ENGINE_CONTRACT_VERSION;
  readonly operation: "prepare";
  readonly request_id: string;
  readonly project: PrepareProjectWire;
  readonly environment: EnvironmentReportWire;
}

export interface PrepareResultWire {
  readonly contract_version: typeof ENGINE_CONTRACT_VERSION;
  readonly request_id: string;
  readonly state: "ready" | "needs_environment" | "blocked";
  readonly requirements: readonly EnvironmentRequirementWire[];
  readonly authoring?: AuthoringExecutionPlanWire | null;
  readonly authoringSources?: Readonly<
    Record<string, AuthoringExecutionPlanWire>
  >;
  readonly diagnostics: readonly PrepareDiagnosticWire[];
}

export interface ResourceReadResultWire {
  readonly operation: "resource.read";
  readonly resource: EnvironmentResourceWire;
}

export interface PackageResultWire {
  readonly operation: "package.inspect" | "package.install";
  readonly fact: PackageFactWire;
}

export interface ExecutableResultWire {
  readonly operation: "executable.resolve" | "executable.version";
  readonly fact: ExecutableFactWire;
}

export interface ProviderEnsureResultWire {
  readonly operation: "provider.ensure";
  readonly fact: ProviderFactWire;
}

export type EnvironmentSuccessWire =
  | ResourceReadResultWire
  | PackageResultWire
  | ExecutableResultWire
  | ProviderEnsureResultWire;

export interface EnvironmentFailureWire {
  readonly operation: EnvironmentOperation;
  readonly status: "unsupported" | "unavailable" | "denied" | "failed";
  readonly message: string;
}

export interface EnvironmentExecutionResult {
  readonly result?: EnvironmentSuccessWire;
  readonly failure?: EnvironmentFailureWire;
}

export interface AuthoringCompletionWire {
  readonly type: "authoring.completed";
  readonly sessionId: string;
  readonly buildId: string;
  readonly itemCount: number;
  readonly digest: string;
}
