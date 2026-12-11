import type {
  WorkflowArtifact,
  WorkflowCapabilityId,
} from "#root/src/capabilities/workflows.js";

export type DeveloperDiagnosticLayer =
  | "document"
  | "structure"
  | "semantic"
  | "runtime";

export interface DeveloperDiagnostic {
  readonly code: string;
  readonly artifact: WorkflowArtifact;
  readonly workflow: WorkflowCapabilityId;
  readonly layer: DeveloperDiagnosticLayer;
  readonly sourcePath: string | null;
  readonly sourceLocation: {
    readonly line: number | null;
    readonly column: number | null;
  } | null;
  readonly relatedResource: string | null;
  readonly message: string;
  readonly remediation: {
    readonly id: string;
    readonly command: readonly string[];
  } | null;
}

export interface DiagnosticInput {
  readonly code: string;
  readonly message: string;
  readonly path?: string | null;
  readonly location?: {
    readonly path: string;
    readonly line: number | null;
    readonly column: number | null;
  } | null;
  readonly layer?: DeveloperDiagnosticLayer;
  readonly relatedResource?: string | null;
  readonly remediation?: {
    readonly id: string;
    readonly command: readonly string[];
  } | null;
}

export function developerDiagnosticLayer(
  code: string,
): DeveloperDiagnosticLayer {
  const value = code.toLowerCase();
  if (
    value.includes("unreachable") ||
    value.includes("not_ready") ||
    value.includes("unavailable") ||
    value.includes("handshake") ||
    value.includes("protocol_mismatch") ||
    value.includes("protocol_unsupported") ||
    value.includes("capability_missing") ||
    value.includes("renderer.version_mismatch") ||
    value.startsWith("author.protocol.") ||
    value.includes("launch_") ||
    value.includes("runtime")
  )
    return "runtime";
  if (
    value.includes(".source.") ||
    value.includes("filesystem") ||
    value.includes("resource") ||
    value.includes("metadata_missing") ||
    value.includes("name_mismatch") ||
    value.includes("version_mismatch") ||
    value.includes("executable_missing")
  )
    return "structure";
  if (
    value.includes("semantic") ||
    value.includes("selection") ||
    value.includes("binding") ||
    value.includes("context") ||
    value.includes("conformance") ||
    value.includes("identity_") ||
    value.includes("render_") ||
    value.includes("analysis_")
  )
    return "semantic";
  return "document";
}

export function developerDiagnostic(
  artifact: WorkflowArtifact,
  workflow: WorkflowCapabilityId,
  input: DiagnosticInput,
): DeveloperDiagnostic {
  return Object.freeze({
    code: input.code,
    artifact,
    workflow,
    layer: input.layer ?? developerDiagnosticLayer(input.code),
    sourcePath: input.path ?? input.location?.path ?? null,
    sourceLocation:
      input.location === null || input.location === undefined
        ? null
        : { line: input.location.line, column: input.location.column },
    relatedResource: input.relatedResource ?? null,
    message: input.message,
    remediation: input.remediation ?? null,
  });
}

export function developerDiagnostics(
  artifact: WorkflowArtifact,
  workflow: WorkflowCapabilityId,
  inputs: readonly DiagnosticInput[],
): readonly DeveloperDiagnostic[] {
  return Object.freeze(
    inputs.map((input) => developerDiagnostic(artifact, workflow, input)),
  );
}
