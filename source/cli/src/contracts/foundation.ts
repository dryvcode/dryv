import { JsonObject } from "./json.ts";

export const CONTRACT_VERSION = "dryv.engine/v1alpha1" as const;

export type DiagnosticSeverity = "info" | "warning" | "error";
export type ArtifactAction = "write" | "delete";
export type GeneratedArtifactKind = "text" | "binary" | "delete";
export type EngineOperation = "prepare" | "validate" | "plan" | "generate";
export type EngineWorkflow =
  | "project.validate"
  | "project.plan"
  | "project.generate"
  | "pack.validate"
  | "pack.test"
  | "author.validate"
  | "author.test";
export type DocumentFamilyName = "ir" | "pack" | "usage";
export type WorkspaceFileKind = "text" | "binary";
export type PlannedArtifactMode = "raw" | "rendered";
export type PlannedArtifactOwnership = "managed" | "scaffold";
export type PlannedPartitionAxis =
  | "subject"
  | "all"
  | "feature"
  | "group"
  | "scope"
  | "global";

function requireText(value: string, field: string): void {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
}

function requireRelativePath(value: string, field = "path"): void {
  requireText(value, field);
  if (value.includes("\\")) {
    throw new TypeError(`${field} must use '/' as the path separator`);
  }
  if (
    value.startsWith("/") ||
    value === ".." ||
    value.startsWith("../") ||
    value.includes("/../")
  ) {
    throw new TypeError(
      `${field} must be a project-relative path without traversal`,
    );
  }
}

export class VirtualFile {
  readonly path: string;
  readonly content: string;

  constructor(path: string, content: string) {
    requireRelativePath(path);
    if (typeof content !== "string") {
      throw new TypeError("VirtualFile content must be a string");
    }
    this.path = path;
    this.content = content;
    Object.freeze(this);
  }
}

/**
 * CLI-side project request context. The wire encoder projects this into the
 * canonical dryv.engine/v1alpha1 operation-specific request shape.
 */
export class EngineRequest {
  readonly contractVersion: typeof CONTRACT_VERSION;
  readonly requestId: string;
  readonly files: readonly VirtualFile[];
  readonly configuration: JsonObject;

  constructor(
    requestId: string,
    files: readonly VirtualFile[],
    configuration = new JsonObject(),
    contractVersion: typeof CONTRACT_VERSION = CONTRACT_VERSION,
  ) {
    requireText(requestId, "requestId");
    if (
      !Array.isArray(files) ||
      files.some((file) => !(file instanceof VirtualFile))
    ) {
      throw new TypeError("EngineRequest files must be VirtualFile values");
    }
    if (!(configuration instanceof JsonObject)) {
      throw new TypeError("EngineRequest configuration must be a JsonObject");
    }
    if (contractVersion !== CONTRACT_VERSION) {
      throw new TypeError(
        `unsupported engine contract version ${contractVersion}`,
      );
    }
    this.contractVersion = contractVersion;
    this.requestId = requestId;
    this.files = Object.freeze([...files]);
    this.configuration = configuration;
    Object.freeze(this);
  }
}

export class SourceLocation {
  readonly path: string;
  readonly line: number | null;
  readonly column: number | null;

  constructor(
    path: string,
    line: number | null = null,
    column: number | null = null,
  ) {
    requireRelativePath(path);
    if (line !== null && (!Number.isInteger(line) || line < 1)) {
      throw new TypeError(
        "SourceLocation line must be a positive integer or null",
      );
    }
    if (column !== null && (!Number.isInteger(column) || column < 1)) {
      throw new TypeError(
        "SourceLocation column must be a positive integer or null",
      );
    }
    this.path = path;
    this.line = line;
    this.column = column;
    Object.freeze(this);
  }
}

export class Diagnostic {
  readonly severity: DiagnosticSeverity;
  readonly code: string;
  readonly message: string;
  readonly source: string;
  readonly location: SourceLocation | null;

  constructor(
    severity: DiagnosticSeverity,
    code: string,
    message: string,
    source: string,
    location: SourceLocation | null = null,
  ) {
    if (!["info", "warning", "error"].includes(severity)) {
      throw new TypeError(
        "Diagnostic severity must be info, warning, or error",
      );
    }
    requireText(code, "code");
    requireText(message, "message");
    requireText(source, "source");
    if (location !== null && !(location instanceof SourceLocation)) {
      throw new TypeError(
        "Diagnostic location must be a SourceLocation or null",
      );
    }
    this.severity = severity;
    this.code = code;
    this.message = message;
    this.source = source;
    this.location = location;
    Object.freeze(this);
  }
}

export class TraceReference {
  readonly kind: string;
  readonly id: string;
  readonly reason: string | null;

  constructor(kind: string, id: string, reason: string | null = null) {
    requireText(kind, "kind");
    requireText(id, "id");
    if (reason !== null && typeof reason !== "string") {
      throw new TypeError("TraceReference reason must be a string or null");
    }
    this.kind = kind;
    this.id = id;
    this.reason = reason;
    Object.freeze(this);
  }
}

export interface SupportedDocument {
  readonly family: DocumentFamilyName;
  readonly version: string;
}

export class EngineCapabilities {
  readonly engineVersion: string;
  readonly workflows: readonly EngineWorkflow[];
  readonly operations: readonly EngineOperation[];
  readonly contractVersion: typeof CONTRACT_VERSION;
  readonly documents: readonly SupportedDocument[];
  readonly workspaceFileKinds: readonly WorkspaceFileKind[];
  readonly environmentProtocolVersions: readonly string[];
  readonly authoringProtocolVersions: readonly string[];
  readonly runtimeIRVersions: readonly string[];

  constructor(
    engineVersion: string,
    operations: readonly EngineOperation[],
    contractVersion: typeof CONTRACT_VERSION,
    documents: readonly SupportedDocument[] = [],
    workspaceFileKinds: readonly WorkspaceFileKind[] = [],
    environmentProtocolVersions: readonly string[] = [],
    authoringProtocolVersions: readonly string[] = [],
    runtimeIRVersions: readonly string[] = [],
    workflows: readonly EngineWorkflow[] = [],
  ) {
    requireText(engineVersion, "engineVersion");
    const allowed: readonly EngineOperation[] = [
      "prepare",
      "validate",
      "plan",
      "generate",
    ];
    if (
      !Array.isArray(operations) ||
      operations.some((operation) => !allowed.includes(operation))
    ) {
      throw new TypeError(
        "EngineCapabilities operations contain an unsupported operation",
      );
    }
    const allowedWorkflows: readonly EngineWorkflow[] = [
      "project.validate",
      "project.plan",
      "project.generate",
      "pack.validate",
      "pack.test",
      "author.validate",
      "author.test",
    ];
    if (
      !Array.isArray(workflows) ||
      workflows.some((workflow) => !allowedWorkflows.includes(workflow))
    ) {
      throw new TypeError(
        "EngineCapabilities workflows contain an unsupported workflow",
      );
    }
    if (contractVersion !== CONTRACT_VERSION) {
      throw new TypeError(
        `unsupported engine contract version ${contractVersion}`,
      );
    }
    for (const document of documents) {
      if (!["ir", "pack", "usage"].includes(document.family)) {
        throw new TypeError(`unsupported document family ${document.family}`);
      }
      requireText(document.version, "document.version");
    }
    if (
      workspaceFileKinds.some((kind) => kind !== "text" && kind !== "binary")
    ) {
      throw new TypeError("unsupported workspace file kind");
    }
    for (const value of [
      ...environmentProtocolVersions,
      ...authoringProtocolVersions,
      ...runtimeIRVersions,
    ])
      requireText(value, "capability version");

    this.engineVersion = engineVersion;
    this.workflows = Object.freeze([...workflows]);
    this.operations = Object.freeze([...operations]);
    this.contractVersion = contractVersion;
    this.documents = Object.freeze(
      documents.map((item) => Object.freeze({ ...item })),
    );
    this.workspaceFileKinds = Object.freeze([...workspaceFileKinds]);
    this.environmentProtocolVersions = Object.freeze([
      ...environmentProtocolVersions,
    ]);
    this.authoringProtocolVersions = Object.freeze([
      ...authoringProtocolVersions,
    ]);
    this.runtimeIRVersions = Object.freeze([...runtimeIRVersions]);
    Object.freeze(this);
  }
}

export class ValidationResult {
  readonly requestId: string;
  readonly valid: boolean;
  readonly diagnostics: readonly Diagnostic[];
  readonly contractVersion: typeof CONTRACT_VERSION;

  constructor(
    requestId: string,
    valid: boolean,
    diagnostics: readonly Diagnostic[],
    contractVersion: typeof CONTRACT_VERSION,
  ) {
    requireText(requestId, "requestId");
    if (typeof valid !== "boolean")
      throw new TypeError("ValidationResult valid must be boolean");
    if (
      !Array.isArray(diagnostics) ||
      diagnostics.some((item) => !(item instanceof Diagnostic))
    ) {
      throw new TypeError(
        "ValidationResult diagnostics must be Diagnostic values",
      );
    }
    if (contractVersion !== CONTRACT_VERSION) {
      throw new TypeError(
        `unsupported validation contract version ${contractVersion}`,
      );
    }
    this.requestId = requestId;
    this.valid = valid;
    this.diagnostics = Object.freeze([...diagnostics]);
    this.contractVersion = contractVersion;
    Object.freeze(this);
  }
}

export class PlannedSubject {
  readonly subject: string;
  readonly ref: string;
  readonly part: string | null;

  constructor(subject: string, ref: string, part: string | null = null) {
    requireText(subject, "planned subject");
    requireText(ref, "planned subject ref");
    if (part !== null) requireText(part, "planned subject part");
    this.subject = subject;
    this.ref = ref;
    this.part = part;
    Object.freeze(this);
  }
}

export class PlannedPartition {
  readonly axis: PlannedPartitionAxis;
  readonly key: string;
  readonly subject: string | null;

  constructor(
    axis: PlannedPartitionAxis,
    key: string,
    subject: string | null = null,
  ) {
    if (
      !["subject", "all", "feature", "group", "scope", "global"].includes(axis)
    ) {
      throw new TypeError("PlannedPartition axis is invalid");
    }
    requireText(key, "planned partition key");
    if (subject !== null) requireText(subject, "planned partition subject");
    this.axis = axis;
    this.key = key;
    this.subject = subject;
    Object.freeze(this);
  }
}

export class PlannedSymbol {
  readonly key: string | null;
  readonly value: string;

  constructor(key: string | null, value: string) {
    if (key !== null) requireText(key, "planned symbol key");
    requireText(value, "planned symbol value");
    this.key = key;
    this.value = value;
    Object.freeze(this);
  }
}

export class PlannedGeneratedDependency {
  readonly template: string;
  readonly consumer: PlannedSubject;
  readonly subject: PlannedSubject;
  readonly path: string;
  readonly symbols: readonly PlannedSymbol[];
  readonly pack: string | null;
  readonly slot: string | null;

  constructor(
    template: string,
    consumer: PlannedSubject,
    subject: PlannedSubject,
    path: string,
    symbols: readonly PlannedSymbol[] = [],
    pack: string | null = null,
    slot: string | null = null,
  ) {
    requireText(template, "planned dependency template");
    if (!(consumer instanceof PlannedSubject)) {
      throw new TypeError(
        "planned dependency consumer must be a PlannedSubject",
      );
    }
    if (!(subject instanceof PlannedSubject)) {
      throw new TypeError(
        "planned dependency subject must be a PlannedSubject",
      );
    }
    requireRelativePath(path, "planned dependency path");
    if (
      !Array.isArray(symbols) ||
      symbols.some((item) => !(item instanceof PlannedSymbol))
    ) {
      throw new TypeError(
        "planned dependency symbols must be PlannedSymbol values",
      );
    }
    if (pack !== null) requireText(pack, "planned dependency pack");
    if (slot !== null) requireText(slot, "planned dependency slot");
    this.template = template;
    this.consumer = consumer;
    this.subject = subject;
    this.path = path;
    this.symbols = Object.freeze([...symbols]);
    this.pack = pack;
    this.slot = slot;
    Object.freeze(this);
  }
}

export class PlannedExportMember {
  readonly template: string | null;
  readonly path: string;
  readonly symbols: readonly PlannedSymbol[];

  constructor(
    template: string | null,
    path: string,
    symbols: readonly PlannedSymbol[] = [],
  ) {
    if (template !== null) requireText(template, "planned export template");
    requireRelativePath(path, "planned export path");
    if (
      !Array.isArray(symbols) ||
      symbols.some((item) => !(item instanceof PlannedSymbol))
    ) {
      throw new TypeError(
        "planned export symbols must be PlannedSymbol values",
      );
    }
    this.template = template;
    this.path = path;
    this.symbols = Object.freeze([...symbols]);
    Object.freeze(this);
  }
}

export class PlannedArtifactTrace {
  readonly packActivation: string;
  readonly packKey: string;
  readonly template: string | null;
  readonly selection: string | null;
  readonly source: string;
  readonly outputName: string | null;
  readonly outputPath: readonly string[];
  readonly rendererExtension: string | null;

  constructor(
    packActivation: string,
    packKey: string,
    template: string | null,
    selection: string | null,
    source: string,
    outputName: string | null,
    outputPath: readonly string[] = [],
    rendererExtension: string | null = null,
  ) {
    requireText(packActivation, "planned trace packActivation");
    requireText(packKey, "planned trace packKey");
    if (template !== null) requireText(template, "planned trace template");
    if (selection !== null) requireText(selection, "planned trace selection");
    requireRelativePath(source, "planned trace source");
    if (outputName !== null)
      requireText(outputName, "planned trace outputName");
    if (
      !Array.isArray(outputPath) ||
      outputPath.some((part) => typeof part !== "string")
    ) {
      throw new TypeError("planned trace outputPath must be strings");
    }
    if (rendererExtension !== null)
      requireText(rendererExtension, "planned trace rendererExtension");
    this.packActivation = packActivation;
    this.packKey = packKey;
    this.template = template;
    this.selection = selection;
    this.source = source;
    this.outputName = outputName;
    this.outputPath = Object.freeze([...outputPath]);
    this.rendererExtension = rendererExtension;
    Object.freeze(this);
  }
}

export class PlannedArtifact {
  readonly id: string;
  readonly pack: string;
  readonly packKey: string;
  readonly template: string | null;
  readonly source: string;
  readonly path: string;
  readonly mode: PlannedArtifactMode;
  readonly ownership: PlannedArtifactOwnership;
  readonly renderer: string | null;
  readonly partition: PlannedPartition | null;
  readonly subjects: readonly PlannedSubject[];
  readonly symbols: readonly PlannedSymbol[];
  readonly dependencies: readonly PlannedGeneratedDependency[];
  readonly exports: readonly PlannedExportMember[];
  readonly trace: PlannedArtifactTrace;

  constructor(
    id: string,
    pack: string,
    packKey: string,
    template: string | null,
    source: string,
    path: string,
    mode: PlannedArtifactMode,
    ownership: PlannedArtifactOwnership,
    renderer: string | null,
    partition: PlannedPartition | null,
    subjects: readonly PlannedSubject[],
    symbols: readonly PlannedSymbol[],
    dependencies: readonly PlannedGeneratedDependency[],
    exports: readonly PlannedExportMember[],
    trace: PlannedArtifactTrace,
  ) {
    requireText(id, "planned artifact id");
    requireText(pack, "pack");
    requireText(packKey, "packKey");
    if (template !== null) requireText(template, "template");
    requireRelativePath(source, "source");
    requireRelativePath(path);
    if (mode !== "raw" && mode !== "rendered")
      throw new TypeError("PlannedArtifact mode must be raw or rendered");
    if (ownership !== "managed" && ownership !== "scaffold") {
      throw new TypeError(
        "PlannedArtifact ownership must be managed or scaffold",
      );
    }
    if (renderer !== null) requireText(renderer, "renderer");
    if (partition !== null && !(partition instanceof PlannedPartition)) {
      throw new TypeError(
        "PlannedArtifact partition must be a PlannedPartition",
      );
    }
    if (
      !Array.isArray(subjects) ||
      subjects.some((item) => !(item instanceof PlannedSubject))
    ) {
      throw new TypeError(
        "PlannedArtifact subjects must be PlannedSubject values",
      );
    }
    if (
      !Array.isArray(symbols) ||
      symbols.some((item) => !(item instanceof PlannedSymbol))
    ) {
      throw new TypeError(
        "PlannedArtifact symbols must be PlannedSymbol values",
      );
    }
    if (
      !Array.isArray(dependencies) ||
      dependencies.some((item) => !(item instanceof PlannedGeneratedDependency))
    ) {
      throw new TypeError(
        "PlannedArtifact dependencies must be PlannedGeneratedDependency values",
      );
    }
    if (
      !Array.isArray(exports) ||
      exports.some((item) => !(item instanceof PlannedExportMember))
    ) {
      throw new TypeError(
        "PlannedArtifact exports must be PlannedExportMember values",
      );
    }
    if (!(trace instanceof PlannedArtifactTrace)) {
      throw new TypeError(
        "PlannedArtifact trace must be a PlannedArtifactTrace",
      );
    }
    this.id = id;
    this.pack = pack;
    this.packKey = packKey;
    this.template = template;
    this.source = source;
    this.path = path;
    this.mode = mode;
    this.ownership = ownership;
    this.renderer = renderer;
    this.partition = partition;
    this.subjects = Object.freeze([...subjects]);
    this.symbols = Object.freeze([...symbols]);
    this.dependencies = Object.freeze([...dependencies]);
    this.exports = Object.freeze([...exports]);
    this.trace = trace;
    Object.freeze(this);
  }
}

export const deliveryRoles = [
  "transport",
  "service",
  "repository",
  "provider",
  "policy",
  "worker",
  "verification",
  "client",
  "interface",
] as const;
export const deliveryModes = [
  "generated",
  "query",
  "rank",
  "provider",
  "service",
  "delegated",
  "interface",
] as const;

export interface DeliveryPlan {
  readonly source: string;
  readonly application: string;
  readonly required: readonly string[];
  readonly excluded: readonly string[];
  readonly responsibilities: readonly {
    readonly id: string;
    readonly operation: string;
    readonly facet: string;
    readonly owner: string;
    readonly role: (typeof deliveryRoles)[number];
    readonly mode: (typeof deliveryModes)[number];
    readonly dependencies: readonly string[];
    readonly guarantees: readonly string[];
    readonly symbols: readonly string[];
    readonly obligations: readonly string[];
    readonly facts: readonly {
      readonly ref: string;
      readonly digest: string;
    }[];
    readonly contract: string;
  }[];
}

export class PlanResult {
  readonly requestId: string;
  readonly success: boolean;
  readonly artifacts: readonly PlannedArtifact[];
  readonly diagnostics: readonly Diagnostic[];
  readonly contractVersion: typeof CONTRACT_VERSION;

  constructor(
    requestId: string,
    artifacts: readonly PlannedArtifact[],
    diagnostics: readonly Diagnostic[],
    contractVersion: typeof CONTRACT_VERSION,
    success = true,
    readonly deliveries: readonly DeliveryPlan[] = [],
  ) {
    requireText(requestId, "requestId");
    if (typeof success !== "boolean")
      throw new TypeError("PlanResult success must be boolean");
    if (
      !Array.isArray(artifacts) ||
      artifacts.some((item) => !(item instanceof PlannedArtifact))
    ) {
      throw new TypeError(
        "PlanResult artifacts must be PlannedArtifact values",
      );
    }
    if (
      !Array.isArray(diagnostics) ||
      diagnostics.some((item) => !(item instanceof Diagnostic))
    ) {
      throw new TypeError("PlanResult diagnostics must be Diagnostic values");
    }
    if (contractVersion !== CONTRACT_VERSION) {
      throw new TypeError(
        `unsupported plan contract version ${contractVersion}`,
      );
    }
    this.requestId = requestId;
    this.success = success;
    this.artifacts = Object.freeze([...artifacts]);
    this.diagnostics = Object.freeze([...diagnostics]);
    this.contractVersion = contractVersion;
    Object.freeze(this);
  }
}

export class GeneratedArtifact {
  readonly id: string;
  readonly path: string;
  readonly action: ArtifactAction;
  readonly kind: GeneratedArtifactKind;
  readonly content: string | Uint8Array | null;
  readonly trace: readonly TraceReference[];
  /** managed: Dryv owns the file. scaffold: written only when missing, then owned by the project. */
  readonly ownership: "managed" | "scaffold";
  readonly pack: string | null;
  readonly artifact: string | null;
  readonly role: string | null;

  constructor(
    id: string,
    path: string,
    action: ArtifactAction,
    content: string | Uint8Array | null,
    trace: readonly TraceReference[],
    kind: GeneratedArtifactKind = action === "delete"
      ? "delete"
      : content instanceof Uint8Array
        ? "binary"
        : "text",
    ownership: "managed" | "scaffold" = "managed",
    pack: string | null = null,
    artifact: string | null = null,
    role: string | null = null,
  ) {
    requireText(id, "generated artifact id");
    requireRelativePath(path);
    if (!["write", "delete"].includes(action)) {
      throw new TypeError("GeneratedArtifact action must be write or delete");
    }
    if (
      !Array.isArray(trace) ||
      trace.some((item) => !(item instanceof TraceReference))
    ) {
      throw new TypeError(
        "GeneratedArtifact trace must be TraceReference values",
      );
    }
    if (kind !== "text" && kind !== "binary" && kind !== "delete") {
      throw new TypeError(
        "GeneratedArtifact kind must be text, binary, or delete",
      );
    }
    if (action === "delete") {
      if (kind !== "delete" || content !== null) {
        throw new TypeError(
          "delete artifacts require kind=delete and null content",
        );
      }
    } else if (kind === "text") {
      if (typeof content !== "string")
        throw new TypeError("text write artifacts require string content");
    } else if (kind === "binary") {
      if (!(content instanceof Uint8Array)) {
        throw new TypeError(
          "binary write artifacts require Uint8Array content",
        );
      }
    } else {
      throw new TypeError("write artifacts cannot use delete kind");
    }
    if (pack !== null) requireText(pack, "generated artifact pack");
    if (artifact !== null) requireText(artifact, "generated artifact artifact");
    if (role !== null) requireText(role, "generated artifact role");
    this.id = id;
    this.path = path;
    this.action = action;
    this.kind = kind;
    this.content = content;
    this.trace = Object.freeze([...trace]);
    this.ownership = ownership;
    this.pack = pack;
    this.artifact = artifact;
    this.role = role;
    Object.freeze(this);
  }
}
