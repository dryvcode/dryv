import {
  ActionInvocation,
  API_PROTOCOL_VERSION,
  API_SERVER_KIND,
  ApiError,
  type ApiGenerationEvent,
  ApiServerInfo,
  ApiTemplateServerInfo,
  ArtifactChunk,
  type ArtifactChunkEncoding,
  ArtifactCompleted,
  ArtifactGenerationTrace,
  type ArtifactOwnership,
  ArtifactStarted,
  type ArtifactStreamKind,
  AuthoringSourceLocation,
  AuthoringSourceProvenance,
  ChangeAnalysis,
  ChangeCause,
  type ChangeCauseKind,
  ContextValueTrace,
  DeterminantFingerprint,
  type DeterminantFingerprintKind,
  GeneratedEffect,
  type GeneratedEffectKind,
  GenerationCompleted,
  GenerationDiagnostic,
  GenerationEvidence,
  GenerationFailed,
  GenerationMetric,
  type GenerationMetricUnit,
  GenerationStarted,
  GenerationTrace,
  GenerationTraceNode,
  ReplayDigest,
  type ReplayDigestKind,
  ResolvedAction,
  SemanticRecordFingerprint,
  TEMPLATE_SERVER_KIND,
  type TracePhase,
  type TraceProvenance,
} from "#root/src/contracts/api.js";
import {
  type ArtifactAction,
  CONTRACT_VERSION,
  type DeliveryPlan,
  Diagnostic,
  type DiagnosticSeverity,
  type DocumentFamilyName,
  deliveryModes,
  deliveryRoles,
  EngineCapabilities,
  type EngineOperation,
  PlannedArtifact,
  type PlannedArtifactMode,
  type PlannedArtifactOwnership,
  PlannedArtifactTrace,
  PlannedExportMember,
  PlannedGeneratedDependency,
  PlannedPartition,
  type PlannedPartitionAxis,
  PlannedSubject,
  PlannedSymbol,
  PlanResult,
  SourceLocation,
  type SupportedDocument,
  TraceReference,
  ValidationResult,
  type WorkspaceFileKind,
} from "#root/src/contracts/foundation.js";
import {
  type ActivityStreamKind,
  ApiClientSessionInfo,
  CLIENT_SESSION_PROTOCOL_VERSION,
} from "#root/src/contracts/session.js";

// Raw JSON is intentionally confined to this parser boundary.
type UnknownObject = Record<string, unknown>;

function object(value: unknown, field: string): UnknownObject {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new TypeError(`${field} must be an object`);
  }
  return value as UnknownObject;
}

function rejectUnknown(
  value: UnknownObject,
  allowed: readonly string[],
  field: string,
): void {
  const unknown = Object.keys(value).filter((key) => !allowed.includes(key));
  if (unknown.length > 0) {
    throw new TypeError(
      `${field} contains unsupported fields: ${unknown.sort().join(", ")}`,
    );
  }
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
  return value;
}

function nullableText(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  return text(value, field);
}

function array(value: unknown, field: string): unknown[] {
  if (!Array.isArray(value)) throw new TypeError(`${field} must be an array`);
  return value;
}

function textArray(value: unknown, field: string): string[] {
  return array(value, field).map((item, index) =>
    text(item, `${field}[${index}]`),
  );
}

function _nullableString(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string")
    throw new TypeError(`${field} must be a string or null`);
  return value;
}

function integer(value: unknown, field: string, minimum = 0): number {
  if (
    typeof value !== "number" ||
    !Number.isInteger(value) ||
    value < minimum
  ) {
    throw new TypeError(`${field} must be an integer >= ${minimum}`);
  }
  return value;
}

function parseJsonText(raw: string, field: string): unknown {
  try {
    return JSON.parse(raw) as unknown;
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    throw new TypeError(`${field} returned invalid JSON: ${message}`);
  }
}

function parseDiagnosticSeverity(value: unknown): DiagnosticSeverity {
  const severity = text(value, "diagnostic.severity");
  if (severity !== "info" && severity !== "warning" && severity !== "error") {
    throw new TypeError("diagnostic.severity must be info, warning, or error");
  }
  return severity;
}

function parseArtifactAction(value: unknown, field = "action"): ArtifactAction {
  const action = text(value, field);
  if (action !== "write" && action !== "delete") {
    throw new TypeError(`${field} must be write or delete`);
  }
  return action;
}

function parseArtifactStreamKind(
  value: unknown,
  action: ArtifactAction,
): ArtifactStreamKind {
  if (value === undefined) return action === "delete" ? "delete" : "text";
  const kind = text(value, "kind");
  if (kind !== "text" && kind !== "binary" && kind !== "delete") {
    throw new TypeError("kind must be text, binary, or delete");
  }
  return kind;
}

function parseArtifactOwnership(value: unknown): ArtifactOwnership {
  if (value === undefined) return "managed";
  const ownership = text(value, "ownership");
  if (ownership !== "managed" && ownership !== "scaffold") {
    throw new TypeError("ownership must be managed or scaffold");
  }
  return ownership;
}

function parseEngineOperation(value: unknown): EngineOperation {
  const operation = text(value, "engine.operations[]");
  if (
    operation !== "prepare" &&
    operation !== "validate" &&
    operation !== "plan" &&
    operation !== "generate"
  ) {
    throw new TypeError(`unsupported engine operation ${operation}`);
  }
  return operation;
}

function parseDocumentFamily(
  value: unknown,
  field: string,
): DocumentFamilyName {
  const family = text(value, field);
  if (family !== "ir" && family !== "pack" && family !== "usage") {
    throw new TypeError(`${field} must be ir, pack, or usage`);
  }
  return family;
}

function parseWorkspaceFileKind(
  value: unknown,
  field: string,
): WorkspaceFileKind {
  const kind = text(value, field);
  if (kind !== "text" && kind !== "binary") {
    throw new TypeError(`${field} must be text or binary`);
  }
  return kind;
}

function parseActivityStreamKind(
  value: unknown,
  field: string,
): ActivityStreamKind {
  const kind = text(value, field);
  if (kind !== "system" && kind !== "project" && kind !== "build") {
    throw new TypeError(`${field} must be system, project, or build`);
  }
  return kind;
}

function parseLocation(value: unknown): SourceLocation | null {
  if (value === null || value === undefined) return null;
  const data = object(value, "location");
  rejectUnknown(data, ["path", "line", "column"], "location");
  const line =
    data.line === null || data.line === undefined ? null : Number(data.line);
  const column =
    data.column === null || data.column === undefined
      ? null
      : Number(data.column);
  if (line !== null && (!Number.isInteger(line) || line < 1)) {
    throw new TypeError("location.line must be a positive integer");
  }
  if (column !== null && (!Number.isInteger(column) || column < 1)) {
    throw new TypeError("location.column must be a positive integer");
  }
  return new SourceLocation(text(data.path, "location.path"), line, column);
}

function parseDiagnostic(value: unknown): Diagnostic {
  const data = object(value, "diagnostic");
  rejectUnknown(
    data,
    ["severity", "code", "message", "source", "location"],
    "diagnostic",
  );
  return new Diagnostic(
    parseDiagnosticSeverity(data.severity),
    text(data.code, "diagnostic.code"),
    text(data.message, "diagnostic.message"),
    text(data.source, "diagnostic.source"),
    parseLocation(data.location),
  );
}

function parseTrace(value: unknown): TraceReference {
  const data = object(value, "trace");
  rejectUnknown(data, ["kind", "id", "reason"], "trace");
  return new TraceReference(
    text(data.kind, "trace.kind"),
    text(data.id, "trace.id"),
    nullableText(data.reason, "trace.reason"),
  );
}

function parsePlannedSubject(value: unknown, field: string): PlannedSubject {
  const data = object(value, field);
  rejectUnknown(data, ["subject", "ref", "part"], field);
  return new PlannedSubject(
    text(data.subject, `${field}.subject`),
    text(data.ref, `${field}.ref`),
    nullableText(data.part, `${field}.part`),
  );
}

function parsePlannedSymbol(value: unknown, field: string): PlannedSymbol {
  const data = object(value, field);
  rejectUnknown(data, ["key", "value"], field);
  return new PlannedSymbol(
    nullableText(data.key, `${field}.key`),
    text(data.value, `${field}.value`),
  );
}

function parsePlannedPartitionAxis(
  value: unknown,
  field: string,
): PlannedPartitionAxis {
  const axis = text(value, field);
  if (
    axis !== "subject" &&
    axis !== "all" &&
    axis !== "feature" &&
    axis !== "group" &&
    axis !== "scope" &&
    axis !== "global"
  ) {
    throw new TypeError(
      `${field} must be subject, all, feature, group, scope, or global`,
    );
  }
  return axis;
}

function parsePlannedPartition(
  value: unknown,
  field: string,
): PlannedPartition | null {
  if (value === null || value === undefined) return null;
  const data = object(value, field);
  rejectUnknown(data, ["axis", "key", "subject"], field);
  return new PlannedPartition(
    parsePlannedPartitionAxis(data.axis, `${field}.axis`),
    text(data.key, `${field}.key`),
    nullableText(data.subject, `${field}.subject`),
  );
}

function parsePlannedArtifactMode(
  value: unknown,
  field: string,
): PlannedArtifactMode {
  const mode = text(value, field);
  if (mode !== "raw" && mode !== "rendered")
    throw new TypeError(`${field} must be raw or rendered`);
  return mode;
}

function parsePlannedArtifactOwnership(
  value: unknown,
  field: string,
): PlannedArtifactOwnership {
  if (value === undefined) return "managed";
  const ownership = text(value, field);
  if (ownership !== "managed" && ownership !== "scaffold") {
    throw new TypeError(`${field} must be managed or scaffold`);
  }
  return ownership;
}

function parsePlannedDependency(
  value: unknown,
  field: string,
): PlannedGeneratedDependency {
  const data = object(value, field);
  rejectUnknown(
    data,
    ["template", "consumer", "subject", "path", "symbols", "pack", "slot"],
    field,
  );
  return new PlannedGeneratedDependency(
    text(data.template, `${field}.template`),
    parsePlannedSubject(data.consumer, `${field}.consumer`),
    parsePlannedSubject(data.subject, `${field}.subject`),
    text(data.path, `${field}.path`),
    array(data.symbols, `${field}.symbols`).map((item, index) =>
      parsePlannedSymbol(item, `${field}.symbols[${index}]`),
    ),
    nullableText(data.pack, `${field}.pack`),
    nullableText(data.slot, `${field}.slot`),
  );
}

function parsePlannedExport(
  value: unknown,
  field: string,
): PlannedExportMember {
  const data = object(value, field);
  rejectUnknown(data, ["template", "path", "symbols"], field);
  return new PlannedExportMember(
    nullableText(data.template, `${field}.template`),
    text(data.path, `${field}.path`),
    array(data.symbols, `${field}.symbols`).map((item, index) =>
      parsePlannedSymbol(item, `${field}.symbols[${index}]`),
    ),
  );
}

function parsePlannedArtifactTrace(
  value: unknown,
  field: string,
): PlannedArtifactTrace {
  const data = object(value, field);
  rejectUnknown(
    data,
    [
      "pack_activation",
      "pack_key",
      "template",
      "selection",
      "source",
      "output_name",
      "output_path",
      "renderer_extension",
    ],
    field,
  );
  return new PlannedArtifactTrace(
    text(data.pack_activation, `${field}.pack_activation`),
    text(data.pack_key, `${field}.pack_key`),
    nullableText(data.template, `${field}.template`),
    nullableText(data.selection, `${field}.selection`),
    text(data.source, `${field}.source`),
    nullableText(data.output_name, `${field}.output_name`),
    textArray(data.output_path, `${field}.output_path`),
    nullableText(data.renderer_extension, `${field}.renderer_extension`),
  );
}

function parsePlannedArtifactValue(
  item: unknown,
  field: string,
): PlannedArtifact {
  const artifact = object(item, field);
  rejectUnknown(
    artifact,
    [
      "id",
      "pack",
      "pack_key",
      "template",
      "source",
      "path",
      "mode",
      "ownership",
      "renderer",
      "partition",
      "subjects",
      "symbols",
      "dependencies",
      "exports",
      "trace",
    ],
    field,
  );
  return new PlannedArtifact(
    text(artifact.id, `${field}.id`),
    text(artifact.pack, `${field}.pack`),
    text(artifact.pack_key, `${field}.pack_key`),
    nullableText(artifact.template, `${field}.template`),
    text(artifact.source, `${field}.source`),
    text(artifact.path, `${field}.path`),
    parsePlannedArtifactMode(artifact.mode, `${field}.mode`),
    parsePlannedArtifactOwnership(artifact.ownership, `${field}.ownership`),
    nullableText(artifact.renderer, `${field}.renderer`),
    parsePlannedPartition(artifact.partition, `${field}.partition`),
    array(artifact.subjects, `${field}.subjects`).map((subject, subjectIndex) =>
      parsePlannedSubject(subject, `${field}.subjects[${subjectIndex}]`),
    ),
    array(artifact.symbols, `${field}.symbols`).map((symbol, symbolIndex) =>
      parsePlannedSymbol(symbol, `${field}.symbols[${symbolIndex}]`),
    ),
    array(artifact.dependencies, `${field}.dependencies`).map(
      (dependency, dependencyIndex) =>
        parsePlannedDependency(
          dependency,
          `${field}.dependencies[${dependencyIndex}]`,
        ),
    ),
    array(artifact.exports, `${field}.exports`).map((exported, exportIndex) =>
      parsePlannedExport(exported, `${field}.exports[${exportIndex}]`),
    ),
    parsePlannedArtifactTrace(artifact.trace, `${field}.trace`),
  );
}

function parseEngineCapabilities(value: unknown): EngineCapabilities {
  const data = object(value, "engine");
  rejectUnknown(
    data,
    [
      "contract_version",
      "engine_version",
      "workflows",
      "operations",
      "documents",
      "workspace_file_kinds",
      "environment_protocol_versions",
      "authoring_protocol_versions",
      "runtime_ir_versions",
    ],
    "engine",
  );
  const contractVersion = text(
    data.contract_version,
    "engine.contract_version",
  );
  if (contractVersion !== CONTRACT_VERSION) {
    throw new TypeError(
      `unsupported engine contract version ${contractVersion}`,
    );
  }

  const documents: SupportedDocument[] = array(
    data.documents ?? [],
    "engine.documents",
  ).map((item, index) => {
    const document = object(item, `engine.documents[${index}]`);
    rejectUnknown(
      document,
      ["family", "version"],
      `engine.documents[${index}]`,
    );
    return {
      family: parseDocumentFamily(
        document.family,
        `engine.documents[${index}].family`,
      ),
      version: text(document.version, `engine.documents[${index}].version`),
    };
  });

  return new EngineCapabilities(
    text(data.engine_version, "engine.engine_version"),
    array(data.operations, "engine.operations").map(parseEngineOperation),
    contractVersion,
    documents,
    array(data.workspace_file_kinds ?? [], "engine.workspace_file_kinds").map(
      (item, index) =>
        parseWorkspaceFileKind(item, `engine.workspace_file_kinds[${index}]`),
    ),
    textArray(
      data.environment_protocol_versions ?? [],
      "engine.environment_protocol_versions",
    ),
    textArray(
      data.authoring_protocol_versions ?? [],
      "engine.authoring_protocol_versions",
    ),
    textArray(data.runtime_ir_versions ?? [], "engine.runtime_ir_versions"),
    textArray(data.workflows ?? [], "engine.workflows").map((workflow) => {
      if (
        workflow !== "project.validate" &&
        workflow !== "project.plan" &&
        workflow !== "project.generate" &&
        workflow !== "pack.validate" &&
        workflow !== "pack.test" &&
        workflow !== "author.validate" &&
        workflow !== "author.test"
      ) {
        throw new TypeError(`unsupported engine workflow ${workflow}`);
      }
      return workflow;
    }),
  );
}

function parseTemplateServerInfo(
  value: unknown,
  index: number,
): ApiTemplateServerInfo {
  const field = `template_servers[${index}]`;
  const data = object(value, field);
  rejectUnknown(
    data,
    [
      "kind",
      "name",
      "version",
      "protocol_version",
      "ready",
      "url",
      "websocket_url",
      "session_url",
      "capabilities",
    ],
    field,
  );
  const kind = text(data.kind, `${field}.kind`);
  if (kind !== TEMPLATE_SERVER_KIND) {
    throw new TypeError(`${field}.kind must be TEMPLATE_SERVER`);
  }
  if (typeof data.ready !== "boolean") {
    throw new TypeError(`${field}.ready must be boolean`);
  }
  return new ApiTemplateServerInfo(
    text(data.name, `${field}.name`),
    text(data.version, `${field}.version`),
    text(data.protocol_version, `${field}.protocol_version`),
    data.ready,
    data.url === null ? null : text(data.url, `${field}.url`),
    data.websocket_url === null
      ? null
      : text(data.websocket_url, `${field}.websocket_url`),
    data.session_url === null
      ? null
      : text(data.session_url, `${field}.session_url`),
    textArray(data.capabilities ?? [], `${field}.capabilities`),
    kind,
  );
}

function parseClientSessionInfo(value: unknown): ApiClientSessionInfo | null {
  if (value === null || value === undefined) return null;
  const data = object(value, "client_session");
  rejectUnknown(
    data,
    [
      "protocol_version",
      "websocket_url",
      "heartbeat_interval_seconds",
      "heartbeat_timeout_seconds",
      "streams",
    ],
    "client_session",
  );
  const protocolVersion = text(
    data.protocol_version,
    "client_session.protocol_version",
  );
  if (protocolVersion !== CLIENT_SESSION_PROTOCOL_VERSION) {
    throw new TypeError(
      `unsupported client session protocol version ${protocolVersion}`,
    );
  }
  return new ApiClientSessionInfo(
    text(data.websocket_url, "client_session.websocket_url"),
    integer(
      data.heartbeat_interval_seconds,
      "client_session.heartbeat_interval_seconds",
      1,
    ),
    integer(
      data.heartbeat_timeout_seconds,
      "client_session.heartbeat_timeout_seconds",
      1,
    ),
    array(data.streams, "client_session.streams").map((item, index) =>
      parseActivityStreamKind(item, `client_session.streams[${index}]`),
    ),
    protocolVersion,
  );
}

export function parseServerInfoText(raw: string): ApiServerInfo {
  const data = object(parseJsonText(raw, "server info"), "server info");
  rejectUnknown(
    data,
    [
      "kind",
      "name",
      "version",
      "protocol_version",
      "url",
      "capabilities",
      "engine",
      "template_servers",
      "client_session",
      "max_request_body_bytes",
    ],
    "server info",
  );
  const kind = text(data.kind, "kind");
  if (kind !== API_SERVER_KIND)
    throw new TypeError("server kind must be DRYV_API");
  const protocolVersion = text(data.protocol_version, "protocol_version");
  if (protocolVersion !== API_PROTOCOL_VERSION) {
    throw new TypeError(`unsupported API protocol version ${protocolVersion}`);
  }
  const maxRequestBodyBytes =
    data.max_request_body_bytes === null ||
    data.max_request_body_bytes === undefined
      ? null
      : integer(data.max_request_body_bytes, "max_request_body_bytes", 1);
  return new ApiServerInfo(
    text(data.name, "name"),
    text(data.version, "version"),
    textArray(data.capabilities, "capabilities"),
    parseEngineCapabilities(data.engine),
    kind,
    protocolVersion,
    nullableText(data.url, "url"),
    array(data.template_servers ?? [], "template_servers").map(
      parseTemplateServerInfo,
    ),
    parseClientSessionInfo(data.client_session),
    maxRequestBodyBytes,
  );
}

export function parseApiErrorText(raw: string): ApiError {
  const data = object(parseJsonText(raw, "API error"), "API error");
  rejectUnknown(data, ["code", "message", "request_id"], "API error");
  return new ApiError(
    text(data.code, "code"),
    text(data.message, "message"),
    nullableText(data.request_id, "request_id"),
  );
}

export function parseValidationResultText(raw: string): ValidationResult {
  const data = object(
    parseJsonText(raw, "validation result"),
    "validation result",
  );
  rejectUnknown(
    data,
    ["contract_version", "request_id", "valid", "diagnostics"],
    "validation result",
  );
  if (typeof data.valid !== "boolean")
    throw new TypeError("valid must be boolean");
  const contractVersion = text(data.contract_version, "contract_version");
  if (contractVersion !== CONTRACT_VERSION) {
    throw new TypeError(
      `unsupported validation contract version ${contractVersion}`,
    );
  }
  return new ValidationResult(
    text(data.request_id, "request_id"),
    data.valid,
    array(data.diagnostics, "diagnostics").map(parseDiagnostic),
    contractVersion,
  );
}

function parseDelivery(value: unknown): DeliveryPlan {
  const plan = object(value, "delivery");
  rejectUnknown(
    plan,
    ["source", "application", "required", "excluded", "responsibilities"],
    "delivery",
  );
  if (typeof plan.application !== "string")
    throw new TypeError("invalid application");
  return {
    source: text(plan.source, "source"),
    application: plan.application,
    required: textArray(plan.required, "required"),
    excluded: textArray(plan.excluded, "excluded"),
    responsibilities: array(plan.responsibilities, "responsibilities").map(
      (entry) => {
        const row = object(entry, "responsibility");
        rejectUnknown(
          row,
          [
            "id",
            "operation",
            "facet",
            "owner",
            "mode",
            "role",
            "dependencies",
            "guarantees",
            "symbols",
            "obligations",
            "contract",
            "facts",
          ],
          "responsibility",
        );
        const role = deliveryRoles.find((item) => item === row.role);
        const mode = deliveryModes.find((item) => item === row.mode);
        if (!role || !mode)
          throw new TypeError("invalid delivery role or mode");
        return {
          role,
          mode,
          id: text(row.id, "id"),
          operation: text(row.operation, "operation"),
          facet: text(row.facet, "facet"),
          owner: text(row.owner, "owner"),
          dependencies: textArray(row.dependencies, "dependencies"),
          guarantees: textArray(row.guarantees, "guarantees"),
          symbols: textArray(row.symbols, "symbols"),
          obligations: textArray(row.obligations, "obligations"),
          contract: text(row.contract, "contract"),
          facts: array(row.facts, "facts").map((item) => {
            const fact = object(item, "fact");
            rejectUnknown(fact, ["ref", "digest"], "fact");
            return {
              ref: text(fact.ref, "ref"),
              digest: text(fact.digest, "digest"),
            };
          }),
        };
      },
    ),
  };
}

export function parsePlanResultText(raw: string): PlanResult {
  const data = object(parseJsonText(raw, "plan result"), "plan result");
  rejectUnknown(
    data,
    [
      "contract_version",
      "request_id",
      "success",
      "artifacts",
      "diagnostics",
      "deliveries",
    ],
    "plan result",
  );
  if (typeof data.success !== "boolean")
    throw new TypeError("plan success must be boolean");
  const artifacts = array(data.artifacts, "artifacts").map((item, index) =>
    parsePlannedArtifactValue(item, `artifacts[${index}]`),
  );
  const contractVersion = text(data.contract_version, "contract_version");
  if (contractVersion !== CONTRACT_VERSION) {
    throw new TypeError(`unsupported plan contract version ${contractVersion}`);
  }
  return new PlanResult(
    text(data.request_id, "request_id"),
    artifacts,
    array(data.diagnostics, "diagnostics").map(parseDiagnostic),
    contractVersion,
    data.success,
    data.deliveries === undefined
      ? []
      : array(data.deliveries, "deliveries").map(parseDelivery),
  );
}

function parseChunkEncoding(value: unknown): ArtifactChunkEncoding {
  const encoding = text(value, "encoding");
  if (encoding !== "text" && encoding !== "base64") {
    throw new TypeError("encoding must be text or base64");
  }
  return encoding;
}

function parseResolvedAction(value: unknown, index: number): ResolvedAction {
  const field = `actions[${index}]`;
  const data = object(value, field);
  rejectUnknown(
    data,
    [
      "id",
      "stage",
      "destination",
      "directory",
      "origins",
      "candidate",
      "files",
      "invocations",
    ],
    field,
  );
  if (data.stage !== "files" && data.stage !== "final") {
    throw new TypeError(`${field}.stage must be files or final`);
  }
  const invocations = array(data.invocations, `${field}.invocations`).map(
    (value, itemIndex) => {
      const invocation = object(value, `${field}.invocations[${itemIndex}]`);
      rejectUnknown(
        invocation,
        ["argv", "scope", "optional"],
        `${field}.invocations[${itemIndex}]`,
      );
      if (
        invocation.scope !== null &&
        invocation.scope !== "runtime" &&
        invocation.scope !== "dev"
      ) {
        throw new TypeError(
          `${field}.invocations[${itemIndex}].scope is invalid`,
        );
      }
      if (typeof invocation.optional !== "boolean")
        throw new TypeError(
          `${field}.invocations[${itemIndex}].optional must be boolean`,
        );
      return new ActionInvocation(
        textArray(invocation.argv, `${field}.invocations[${itemIndex}].argv`),
        invocation.scope,
        invocation.optional,
      );
    },
  );
  return new ResolvedAction(
    text(data.id, `${field}.id`),
    data.stage,
    text(data.destination, `${field}.destination`),
    text(data.directory, `${field}.directory`),
    textArray(data.origins, `${field}.origins`),
    data.candidate === null ? null : text(data.candidate, `${field}.candidate`),
    textArray(data.files, `${field}.files`),
    invocations,
  );
}

function parseTracePhase(value: unknown, field: string): TracePhase {
  const phase = text(value, field);
  if (
    phase !== "semantic" &&
    phase !== "selection" &&
    phase !== "planning" &&
    phase !== "analysis" &&
    phase !== "context" &&
    phase !== "render" &&
    phase !== "write" &&
    phase !== "diagnostic"
  ) {
    throw new TypeError(`${field} is invalid`);
  }
  return phase;
}

function parseTraceProvenance(value: unknown, field: string): TraceProvenance {
  const provenance = text(value, field);
  if (
    provenance !== "semantic" &&
    provenance !== "semantic-derived" &&
    provenance !== "planning" &&
    provenance !== "scope-metadata" &&
    provenance !== "presentation"
  ) {
    throw new TypeError(`${field} is invalid`);
  }
  return provenance;
}

function parseReplayDigestKind(
  value: unknown,
  field: string,
): ReplayDigestKind {
  const kind = text(value, field);
  if (
    kind !== "semantic" &&
    kind !== "pack" &&
    kind !== "template-closure" &&
    kind !== "requirements" &&
    kind !== "plan" &&
    kind !== "context" &&
    kind !== "rendered"
  ) {
    throw new TypeError(`${field} is invalid`);
  }
  return kind;
}

function parseGenerationMetricUnit(
  value: unknown,
  field: string,
): GenerationMetricUnit {
  const unit = text(value, field);
  if (unit !== "count" && unit !== "bytes" && unit !== "milliseconds") {
    throw new TypeError(`${field} is invalid`);
  }
  return unit;
}

function parseGenerationTraceNode(
  value: unknown,
  field: string,
): GenerationTraceNode {
  const data = object(value, field);
  rejectUnknown(
    data,
    ["id", "phase", "subject", "references", "reason"],
    field,
  );
  return new GenerationTraceNode(
    text(data.id, `${field}.id`),
    parseTracePhase(data.phase, `${field}.phase`),
    text(data.subject, `${field}.subject`),
    textArray(data.references, `${field}.references`),
    nullableText(data.reason, `${field}.reason`),
  );
}

function parseContextValueTrace(
  value: unknown,
  field: string,
): ContextValueTrace {
  const data = object(value, field);
  rejectUnknown(
    data,
    ["path", "provider", "provenance", "semanticRefs"],
    field,
  );
  return new ContextValueTrace(
    text(data.path, `${field}.path`),
    text(data.provider, `${field}.provider`),
    parseTraceProvenance(data.provenance, `${field}.provenance`),
    textArray(data.semanticRefs ?? [], `${field}.semanticRefs`),
  );
}

function parseSemanticRecordFingerprint(
  value: unknown,
  field: string,
): SemanticRecordFingerprint {
  const data = object(value, field);
  rejectUnknown(data, ["kind", "ref", "digest", "source"], field);
  return new SemanticRecordFingerprint(
    text(data.kind, `${field}.kind`),
    text(data.ref, `${field}.ref`),
    text(data.digest, `${field}.digest`),
    nullableText(data.source, `${field}.source`),
  );
}

function parseAuthoringSourceLocation(
  value: unknown,
  field: string,
): AuthoringSourceLocation | null {
  if (value === null || value === undefined) return null;
  const data = object(value, field);
  rejectUnknown(data, ["path", "line", "column"], field);
  const line =
    data.line === null || data.line === undefined
      ? null
      : integer(data.line, `${field}.line`, 1);
  const column =
    data.column === null || data.column === undefined
      ? null
      : integer(data.column, `${field}.column`, 1);
  return new AuthoringSourceLocation(
    text(data.path, `${field}.path`),
    line,
    column,
  );
}

function parseAuthoringSourceProvenance(
  value: unknown,
  field: string,
): AuthoringSourceProvenance {
  const data = object(value, field);
  rejectUnknown(data, ["ref", "location", "available"], field);
  if (typeof data.available !== "boolean")
    throw new TypeError(`${field}.available must be boolean`);
  return new AuthoringSourceProvenance(
    text(data.ref, `${field}.ref`),
    parseAuthoringSourceLocation(data.location, `${field}.location`),
    data.available,
  );
}

function parseDeterminantFingerprintKind(
  value: unknown,
  field: string,
): DeterminantFingerprintKind {
  if (
    value !== "pack" &&
    value !== "usage" &&
    value !== "capability-binding" &&
    value !== "planning" &&
    value !== "template-resource" &&
    value !== "renderer-provider" &&
    value !== "renderer-configuration" &&
    value !== "requirements" &&
    value !== "context" &&
    value !== "rendered"
  ) {
    throw new TypeError(`${field} is not a determinant fingerprint kind`);
  }
  return value;
}

function parseDeterminantFingerprint(
  value: unknown,
  field: string,
): DeterminantFingerprint {
  const data = object(value, field);
  rejectUnknown(data, ["kind", "subject", "digest"], field);
  return new DeterminantFingerprint(
    parseDeterminantFingerprintKind(data.kind, `${field}.kind`),
    text(data.subject, `${field}.subject`),
    text(data.digest, `${field}.digest`),
  );
}

function parseArtifactGenerationTrace(
  value: unknown,
  field: string,
): ArtifactGenerationTrace {
  const data = object(value, field);
  rejectUnknown(
    data,
    [
      "source",
      "artifact",
      "path",
      "nodeIds",
      "requestedPaths",
      "materializedPaths",
      "unmaterializedPaths",
      "context",
      "determinants",
    ],
    field,
  );
  return new ArtifactGenerationTrace(
    text(data.artifact, `${field}.artifact`),
    text(data.path, `${field}.path`),
    textArray(data.nodeIds, `${field}.nodeIds`),
    textArray(data.requestedPaths, `${field}.requestedPaths`),
    textArray(data.materializedPaths, `${field}.materializedPaths`),
    textArray(data.unmaterializedPaths, `${field}.unmaterializedPaths`),
    array(data.context, `${field}.context`).map((item, index) =>
      parseContextValueTrace(item, `${field}.context[${index}]`),
    ),
    array(data.determinants ?? [], `${field}.determinants`).map((item, index) =>
      parseDeterminantFingerprint(item, `${field}.determinants[${index}]`),
    ),
    nullableText(data.source, `${field}.source`),
  );
}

function parseReplayDigest(value: unknown, field: string): ReplayDigest {
  const data = object(value, field);
  rejectUnknown(data, ["kind", "subject", "digest"], field);
  return new ReplayDigest(
    parseReplayDigestKind(data.kind, `${field}.kind`),
    text(data.subject, `${field}.subject`),
    text(data.digest, `${field}.digest`),
  );
}

function parseGenerationMetric(
  value: unknown,
  field: string,
): GenerationMetric {
  const data = object(value, field);
  rejectUnknown(data, ["name", "value", "unit", "artifact"], field);
  if (
    typeof data.value !== "number" ||
    Number.isNaN(data.value) ||
    data.value < 0
  ) {
    throw new TypeError(`${field}.value must be a non-negative number`);
  }
  return new GenerationMetric(
    text(data.name, `${field}.name`),
    data.value,
    parseGenerationMetricUnit(data.unit, `${field}.unit`),
    nullableText(data.artifact, `${field}.artifact`),
  );
}

const PATH_LIST_KEYS = [
  "requestedPaths",
  "materializedPaths",
  "unmaterializedPaths",
] as const;

/**
 * A trace sent with the `path_table` option lists each path once in `paths` and the artifact traces hold
 * positions in it. Expand them so the rest of the client sees the same plain trace as before. Without a
 * table the artifact is returned unchanged.
 */
function expandArtifactPaths(
  value: unknown,
  table: unknown,
  field: string,
): unknown {
  if (table === undefined) return value;
  const paths = textArray(table, "generation trace.paths");
  const data = object(value, field);
  const lookup = (index: unknown, name: string): string => {
    const path =
      typeof index === "number" && Number.isInteger(index)
        ? paths[index]
        : undefined;
    if (path === undefined) {
      throw new TypeError(
        `${name} must be a position in generation trace.paths`,
      );
    }
    return path;
  };
  const expanded: Record<string, unknown> = { ...data };
  for (const key of PATH_LIST_KEYS) {
    expanded[key] = array(data[key], `${field}.${key}`).map((index, at) =>
      lookup(index, `${field}.${key}[${at}]`),
    );
  }
  expanded.context = array(data.context, `${field}.context`).map(
    (entry, at) => {
      const item = object(entry, `${field}.context[${at}]`);
      return {
        ...item,
        path: lookup(item.path, `${field}.context[${at}].path`),
      };
    },
  );
  return expanded;
}

function parseGenerationTrace(value: unknown): GenerationTrace | null {
  if (value === null || value === undefined) return null;
  const trace = object(value, "generation trace");
  rejectUnknown(
    trace,
    [
      "version",
      "nodes",
      "artifacts",
      "semanticRecords",
      "authoringProvenance",
      "replay",
      "metrics",
      "valuesRedacted",
      "paths",
    ],
    "generation trace",
  );
  if (
    text(trace.version, "generation trace.version") !== "dryv.trace/v1alpha1"
  ) {
    throw new TypeError("unsupported generation trace version");
  }
  if (trace.valuesRedacted !== true) {
    throw new TypeError("generation trace values must be redacted");
  }
  return new GenerationTrace(
    "dryv.trace/v1alpha1",
    array(trace.nodes, "generation trace.nodes").map((item, index) =>
      parseGenerationTraceNode(item, `generation trace.nodes[${index}]`),
    ),
    array(trace.artifacts, "generation trace.artifacts").map((item, index) =>
      parseArtifactGenerationTrace(
        expandArtifactPaths(
          item,
          trace.paths,
          `generation trace.artifacts[${index}]`,
        ),
        `generation trace.artifacts[${index}]`,
      ),
    ),
    array(trace.semanticRecords ?? [], "generation trace.semanticRecords").map(
      (item, index) =>
        parseSemanticRecordFingerprint(
          item,
          `generation trace.semanticRecords[${index}]`,
        ),
    ),
    array(
      trace.authoringProvenance ?? [],
      "generation trace.authoringProvenance",
    ).map((item, index) =>
      parseAuthoringSourceProvenance(
        item,
        `generation trace.authoringProvenance[${index}]`,
      ),
    ),
    array(trace.replay, "generation trace.replay").map((item, index) =>
      parseReplayDigest(item, `generation trace.replay[${index}]`),
    ),
    array(trace.metrics, "generation trace.metrics").map((item, index) =>
      parseGenerationMetric(item, `generation trace.metrics[${index}]`),
    ),
    true,
  );
}

export function parseGenerationEvidence(
  value: unknown,
): GenerationEvidence | null {
  if (value === null || value === undefined) return null;
  const data = object(value, "generation evidence");
  rejectUnknown(data, ["version", "trace", "artifacts"], "generation evidence");
  return new GenerationEvidence(
    text(
      data.version,
      "generation evidence.version",
    ) as "dryv.generation-evidence/v1alpha1",
    parseGenerationTrace(data.trace) ??
      (() => {
        throw new TypeError("generation evidence.trace is required");
      })(),
    array(data.artifacts, "generation evidence.artifacts").map((item, index) =>
      parsePlannedArtifactValue(
        item,
        `generation evidence.artifacts[${index}]`,
      ),
    ),
  );
}

function parseChangeCauseKind(value: unknown, field: string): ChangeCauseKind {
  const kind = text(value, field);
  if (
    ![
      "semantic-record",
      "pack",
      "usage",
      "capability-binding",
      "planning",
      "template-resource",
      "renderer-provider",
      "renderer-configuration",
      "requirements",
      "context",
      "rendered",
    ].includes(kind)
  )
    throw new TypeError(`${field} is invalid`);
  return kind as ChangeCauseKind;
}

function parseGeneratedEffectKind(
  value: unknown,
  field: string,
): GeneratedEffectKind {
  const kind = text(value, field);
  if (
    ![
      "artifact-introduced",
      "artifact-removed",
      "artifact-changed",
      "path-changed",
      "symbol-changed",
      "generated-dependency-changed",
      "export-changed",
      "generated-dependent-affected",
    ].includes(kind)
  )
    throw new TypeError(`${field} is invalid`);
  return kind as GeneratedEffectKind;
}

export function parseChangeAnalysis(value: unknown): ChangeAnalysis | null {
  if (value === null || value === undefined) return null;
  const data = object(value, "change analysis");
  rejectUnknown(data, ["version", "causes", "effects"], "change analysis");
  return new ChangeAnalysis(
    text(
      data.version,
      "change analysis.version",
    ) as "dryv.change-analysis/v1alpha1",
    array(data.causes, "change analysis.causes").map((item, index) => {
      const cause = object(item, `change analysis.causes[${index}]`);
      rejectUnknown(
        cause,
        [
          "id",
          "kind",
          "subject",
          "previousDigest",
          "currentDigest",
          "affectedArtifacts",
        ],
        `change analysis.causes[${index}]`,
      );
      return new ChangeCause(
        text(cause.id, `change analysis.causes[${index}].id`),
        parseChangeCauseKind(
          cause.kind,
          `change analysis.causes[${index}].kind`,
        ),
        text(cause.subject, `change analysis.causes[${index}].subject`),
        nullableText(
          cause.previousDigest,
          `change analysis.causes[${index}].previousDigest`,
        ),
        nullableText(
          cause.currentDigest,
          `change analysis.causes[${index}].currentDigest`,
        ),
        textArray(
          cause.affectedArtifacts,
          `change analysis.causes[${index}].affectedArtifacts`,
        ),
      );
    }),
    array(data.effects, "change analysis.effects").map((item, index) => {
      const effect = object(item, `change analysis.effects[${index}]`);
      rejectUnknown(
        effect,
        ["id", "kind", "artifact", "previousPath", "currentPath", "causes"],
        `change analysis.effects[${index}]`,
      );
      return new GeneratedEffect(
        text(effect.id, `change analysis.effects[${index}].id`),
        parseGeneratedEffectKind(
          effect.kind,
          `change analysis.effects[${index}].kind`,
        ),
        text(effect.artifact, `change analysis.effects[${index}].artifact`),
        nullableText(
          effect.previousPath,
          `change analysis.effects[${index}].previousPath`,
        ),
        nullableText(
          effect.currentPath,
          `change analysis.effects[${index}].currentPath`,
        ),
        textArray(effect.causes, `change analysis.effects[${index}].causes`),
      );
    }),
  );
}

export function parseGenerationEventText(raw: string): ApiGenerationEvent {
  const data = object(
    parseJsonText(raw, "generation event"),
    "generation event",
  );
  const type = text(data.type, "type");
  const apiVersion = text(data.api_version, "api_version");
  if (apiVersion !== API_PROTOCOL_VERSION) {
    throw new TypeError(`unsupported API protocol version ${apiVersion}`);
  }
  const requestId = text(data.request_id, "request_id");
  switch (type) {
    case "generation.started":
      rejectUnknown(data, ["api_version", "request_id", "type"], type);
      return new GenerationStarted(requestId);
    case "generation.diagnostic":
      rejectUnknown(
        data,
        ["api_version", "request_id", "type", "diagnostic"],
        type,
      );
      return new GenerationDiagnostic(
        requestId,
        parseDiagnostic(data.diagnostic),
      );
    case "artifact.started": {
      rejectUnknown(
        data,
        [
          "api_version",
          "request_id",
          "type",
          "id",
          "pack",
          "artifact",
          "role",
          "kind",
          "path",
          "action",
          "trace",
          "ownership",
        ],
        type,
      );
      const action = parseArtifactAction(data.action);
      const artifact = text(data.artifact, "artifact");
      return new ArtifactStarted(
        requestId,
        data.id === undefined ? artifact : text(data.id, "id"),
        text(data.path, "path"),
        action,
        array(data.trace, "trace").map(parseTrace),
        text(data.pack, "pack"),
        artifact,
        text(data.role, "role"),
        parseArtifactStreamKind(data.kind, action),
        parseArtifactOwnership(data.ownership),
      );
    }
    case "artifact.chunk":
      rejectUnknown(
        data,
        ["api_version", "request_id", "type", "path", "content", "encoding"],
        type,
      );
      if (typeof data.content !== "string")
        throw new TypeError("content must be a string");
      return new ArtifactChunk(
        requestId,
        text(data.path, "path"),
        data.content,
        parseChunkEncoding(data.encoding),
      );
    case "artifact.completed":
      rejectUnknown(data, ["api_version", "request_id", "type", "path"], type);
      return new ArtifactCompleted(requestId, text(data.path, "path"));
    case "generation.completed":
      rejectUnknown(
        data,
        [
          "api_version",
          "request_id",
          "type",
          "trace",
          "evidence",
          "changeAnalysis",
          "actions",
        ],
        type,
      );
      return new GenerationCompleted(
        requestId,
        parseGenerationTrace(data.trace),
        parseGenerationEvidence(data.evidence),
        parseChangeAnalysis(data.changeAnalysis),
        data.actions === undefined
          ? []
          : array(data.actions, "actions").map(parseResolvedAction),
      );
    case "generation.failed":
      rejectUnknown(
        data,
        ["api_version", "request_id", "type", "message", "trace"],
        type,
      );
      return new GenerationFailed(
        requestId,
        text(data.message, "message"),
        parseGenerationTrace(data.trace),
      );
    default:
      throw new TypeError(`unsupported generation event type ${type}`);
  }
}
