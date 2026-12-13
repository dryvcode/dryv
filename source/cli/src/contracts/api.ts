import {
  type ArtifactAction,
  Diagnostic,
  EngineCapabilities,
  PlannedArtifact,
  TraceReference,
} from "./foundation.ts";
import { ApiClientSessionInfo } from "./session.ts";

export const API_PROTOCOL_VERSION = "dryv.api/v1alpha1" as const;
export const API_SERVER_KIND = "DRYV_API" as const;
export const TEMPLATE_SERVER_KIND = "TEMPLATE_SERVER" as const;

function requireText(value: string, field: string): void {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
}

function requireUrl(
  value: string,
  field: string,
  protocols: readonly string[],
): void {
  requireText(value, field);
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new TypeError(`${field} must be an absolute URL`);
  }
  if (!protocols.includes(parsed.protocol)) {
    throw new TypeError(`${field} must use ${protocols.join(" or ")}`);
  }
}

export class ApiTemplateServerInfo {
  readonly kind: typeof TEMPLATE_SERVER_KIND;
  readonly name: string;
  readonly version: string;
  readonly protocolVersion: string;
  readonly ready: boolean;
  /** The three addresses are null for a server the Engine started itself. */
  readonly url: string | null;
  readonly websocketUrl: string | null;
  readonly sessionUrl: string | null;
  readonly capabilities: readonly string[];

  constructor(
    name: string,
    version: string,
    protocolVersion: string,
    ready: boolean,
    url: string | null,
    websocketUrl: string | null,
    sessionUrl: string | null,
    capabilities: readonly string[],
    kind: typeof TEMPLATE_SERVER_KIND = TEMPLATE_SERVER_KIND,
  ) {
    requireText(name, "template server name");
    requireText(version, "template server version");
    requireText(protocolVersion, "template server protocolVersion");
    if (kind !== TEMPLATE_SERVER_KIND) {
      throw new TypeError("ApiTemplateServerInfo kind must be TEMPLATE_SERVER");
    }
    if (typeof ready !== "boolean") {
      throw new TypeError("template server ready must be boolean");
    }
    if (url !== null)
      requireUrl(url, "template server url", ["http:", "https:"]);
    if (websocketUrl !== null)
      requireUrl(websocketUrl, "template server websocketUrl", ["ws:", "wss:"]);
    if (sessionUrl !== null)
      requireUrl(sessionUrl, "template server sessionUrl", ["http:", "https:"]);
    if (
      !Array.isArray(capabilities) ||
      capabilities.some(
        (item) => typeof item !== "string" || item.trim() === "",
      )
    ) {
      throw new TypeError(
        "template server capabilities must be non-empty strings",
      );
    }
    this.kind = kind;
    this.name = name;
    this.version = version;
    this.protocolVersion = protocolVersion;
    this.ready = ready;
    this.url = url;
    this.websocketUrl = websocketUrl;
    this.sessionUrl = sessionUrl;
    this.capabilities = Object.freeze([...capabilities]);
    Object.freeze(this);
  }
}

export class ApiServerInfo {
  readonly kind: typeof API_SERVER_KIND;
  readonly name: string;
  readonly version: string;
  readonly protocolVersion: typeof API_PROTOCOL_VERSION;
  readonly capabilities: readonly string[];
  readonly engine: EngineCapabilities;
  readonly url: string | null;
  readonly templateServers: readonly ApiTemplateServerInfo[];
  readonly clientSession: ApiClientSessionInfo | null;
  readonly maxRequestBodyBytes: number | null;

  constructor(
    name: string,
    version: string,
    capabilities: readonly string[],
    engine: EngineCapabilities,
    kind: typeof API_SERVER_KIND = API_SERVER_KIND,
    protocolVersion: typeof API_PROTOCOL_VERSION = API_PROTOCOL_VERSION,
    url: string | null = null,
    templateServers: readonly ApiTemplateServerInfo[] = [],
    clientSession: ApiClientSessionInfo | null = null,
    maxRequestBodyBytes: number | null = null,
  ) {
    requireText(name, "name");
    requireText(version, "version");
    if (kind !== API_SERVER_KIND)
      throw new TypeError("ApiServerInfo kind must be DRYV_API");
    if (protocolVersion !== API_PROTOCOL_VERSION) {
      throw new TypeError(
        `unsupported API protocol version ${protocolVersion}`,
      );
    }
    if (
      !Array.isArray(capabilities) ||
      capabilities.some(
        (item) => typeof item !== "string" || item.trim() === "",
      )
    ) {
      throw new TypeError(
        "ApiServerInfo capabilities must be non-empty strings",
      );
    }
    if (!(engine instanceof EngineCapabilities)) {
      throw new TypeError("ApiServerInfo engine must be EngineCapabilities");
    }
    if (url !== null) requireUrl(url, "ApiServerInfo url", ["http:", "https:"]);
    if (
      !Array.isArray(templateServers) ||
      templateServers.some((item) => !(item instanceof ApiTemplateServerInfo))
    ) {
      throw new TypeError(
        "ApiServerInfo templateServers must contain ApiTemplateServerInfo values",
      );
    }
    if (
      clientSession !== null &&
      !(clientSession instanceof ApiClientSessionInfo)
    ) {
      throw new TypeError(
        "ApiServerInfo clientSession must be ApiClientSessionInfo",
      );
    }
    if (
      maxRequestBodyBytes !== null &&
      (!Number.isSafeInteger(maxRequestBodyBytes) || maxRequestBodyBytes <= 0)
    ) {
      throw new TypeError(
        "ApiServerInfo maxRequestBodyBytes must be a positive integer",
      );
    }
    this.kind = kind;
    this.name = name;
    this.version = version;
    this.protocolVersion = protocolVersion;
    this.capabilities = Object.freeze([...capabilities]);
    this.engine = engine;
    this.url = url;
    this.templateServers = Object.freeze([...templateServers]);
    this.clientSession = clientSession;
    this.maxRequestBodyBytes = maxRequestBodyBytes;
    Object.freeze(this);
  }
}

export class ApiError {
  readonly code: string;
  readonly message: string;
  readonly requestId: string | null;

  constructor(code: string, message: string, requestId: string | null = null) {
    requireText(code, "code");
    requireText(message, "message");
    if (requestId !== null) requireText(requestId, "requestId");
    this.code = code;
    this.message = message;
    this.requestId = requestId;
    Object.freeze(this);
  }
}

abstract class GenerationEventBase {
  readonly apiVersion = API_PROTOCOL_VERSION;
  readonly requestId: string;

  protected constructor(requestId: string) {
    requireText(requestId, "requestId");
    this.requestId = requestId;
  }
}

export class GenerationStarted extends GenerationEventBase {
  readonly type = "generation.started" as const;
  constructor(requestId: string) {
    super(requestId);
    Object.freeze(this);
  }
}

export class GenerationDiagnostic extends GenerationEventBase {
  readonly type = "generation.diagnostic" as const;
  readonly diagnostic: Diagnostic;

  constructor(requestId: string, diagnostic: Diagnostic) {
    super(requestId);
    if (!(diagnostic instanceof Diagnostic))
      throw new TypeError("diagnostic must be Diagnostic");
    this.diagnostic = diagnostic;
    Object.freeze(this);
  }
}

export type ArtifactStreamKind = "text" | "binary" | "delete";
/** managed: Dryv owns the file. scaffold: written only when missing, then owned by the project. */
export type ArtifactOwnership = "managed" | "scaffold";

export class ArtifactStarted extends GenerationEventBase {
  readonly type = "artifact.started" as const;
  readonly id: string;
  readonly pack: string;
  readonly artifact: string;
  readonly path: string;
  readonly action: ArtifactAction;
  readonly role: string;
  readonly kind: ArtifactStreamKind;
  readonly trace: readonly TraceReference[];
  readonly ownership: ArtifactOwnership;

  constructor(
    requestId: string,
    id: string,
    path: string,
    action: ArtifactAction,
    trace: readonly TraceReference[],
    pack = "unknown",
    artifact = path,
    role = "generated",
    kind: ArtifactStreamKind = action === "delete" ? "delete" : "text",
    ownership: ArtifactOwnership = "managed",
  ) {
    super(requestId);
    requireText(id, "artifact id");
    requireText(pack, "pack");
    requireText(artifact, "artifact");
    requireText(path, "path");
    requireText(role, "role");
    if (!["write", "delete"].includes(action)) {
      throw new TypeError("artifact action must be write or delete");
    }
    if (
      !Array.isArray(trace) ||
      trace.some((item) => !(item instanceof TraceReference))
    ) {
      throw new TypeError("trace must contain TraceReference values");
    }
    if (kind !== "text" && kind !== "binary" && kind !== "delete") {
      throw new TypeError("artifact kind must be text, binary, or delete");
    }
    if (action === "delete" && kind !== "delete") {
      throw new TypeError("delete artifact must use delete kind");
    }
    if (action === "write" && kind === "delete") {
      throw new TypeError("write artifact must use text or binary kind");
    }
    this.id = id;
    this.pack = pack;
    this.artifact = artifact;
    this.path = path;
    this.action = action;
    this.role = role;
    if (ownership !== "managed" && ownership !== "scaffold") {
      throw new TypeError("artifact ownership must be managed or scaffold");
    }
    this.kind = kind;
    this.trace = Object.freeze([...trace]);
    this.ownership = ownership;
    Object.freeze(this);
  }
}

export type ArtifactChunkEncoding = "text" | "base64";

export class ArtifactChunk extends GenerationEventBase {
  readonly type = "artifact.chunk" as const;
  readonly path: string;
  readonly content: string;
  readonly encoding: ArtifactChunkEncoding;

  constructor(
    requestId: string,
    path: string,
    content: string,
    encoding: ArtifactChunkEncoding = "text",
  ) {
    super(requestId);
    requireText(path, "path");
    if (typeof content !== "string") {
      throw new TypeError("artifact chunk content must be a string");
    }
    if (encoding !== "text" && encoding !== "base64") {
      throw new TypeError("artifact chunk encoding must be text or base64");
    }
    this.path = path;
    this.content = content;
    this.encoding = encoding;
    Object.freeze(this);
  }
}

export class ArtifactCompleted extends GenerationEventBase {
  readonly type = "artifact.completed" as const;
  readonly path: string;

  constructor(requestId: string, path: string) {
    super(requestId);
    requireText(path, "path");
    this.path = path;
    Object.freeze(this);
  }
}

export type TracePhase =
  | "semantic"
  | "selection"
  | "planning"
  | "analysis"
  | "context"
  | "render"
  | "write"
  | "diagnostic";
export type TraceProvenance =
  | "semantic"
  | "semantic-derived"
  | "planning"
  | "scope-metadata"
  | "presentation";
export type ReplayDigestKind =
  | "semantic"
  | "pack"
  | "template-closure"
  | "requirements"
  | "plan"
  | "context"
  | "rendered";
export type DeterminantFingerprintKind =
  | "pack"
  | "usage"
  | "capability-binding"
  | "planning"
  | "template-resource"
  | "renderer-provider"
  | "renderer-configuration"
  | "requirements"
  | "context"
  | "rendered";
export type GenerationMetricUnit = "count" | "bytes" | "milliseconds";

export class GenerationTraceNode {
  readonly id: string;
  readonly phase: TracePhase;
  readonly subject: string;
  readonly references: readonly string[];
  readonly reason: string | null;

  constructor(
    id: string,
    phase: TracePhase,
    subject: string,
    references: readonly string[],
    reason: string | null = null,
  ) {
    requireText(id, "trace node id");
    if (
      ![
        "semantic",
        "selection",
        "planning",
        "analysis",
        "context",
        "render",
        "write",
        "diagnostic",
      ].includes(phase)
    ) {
      throw new TypeError("trace node phase is invalid");
    }
    requireText(subject, "trace node subject");
    if (
      !Array.isArray(references) ||
      references.some((item) => typeof item !== "string" || item.length === 0)
    ) {
      throw new TypeError("trace node references must be non-empty strings");
    }
    if (reason !== null) requireText(reason, "trace node reason");
    this.id = id;
    this.phase = phase;
    this.subject = subject;
    this.references = Object.freeze([...references]);
    this.reason = reason;
    Object.freeze(this);
  }
}

export class ContextValueTrace {
  readonly path: string;
  readonly provider: string;
  readonly provenance: TraceProvenance;
  readonly semanticRefs: readonly string[];

  constructor(
    path: string,
    provider: string,
    provenance: TraceProvenance,
    semanticRefs: readonly string[] = [],
  ) {
    requireText(path, "context trace path");
    requireText(provider, "context trace provider");
    if (
      ![
        "semantic",
        "semantic-derived",
        "planning",
        "scope-metadata",
        "presentation",
      ].includes(provenance)
    ) {
      throw new TypeError("context trace provenance is invalid");
    }
    if (
      !Array.isArray(semanticRefs) ||
      semanticRefs.some(
        (item) => typeof item !== "string" || item.trim() === "",
      )
    ) {
      throw new TypeError(
        "context trace semanticRefs must be non-empty strings",
      );
    }
    this.path = path;
    this.provider = provider;
    this.provenance = provenance;
    this.semanticRefs = Object.freeze([...semanticRefs]);
    Object.freeze(this);
  }
}

export class SemanticRecordFingerprint {
  readonly source: string | null;
  readonly kind: string;
  readonly ref: string;
  readonly digest: string;

  constructor(
    kind: string,
    ref: string,
    digest: string,
    source: string | null = null,
  ) {
    requireText(kind, "semantic record kind");
    requireText(ref, "semantic record ref");
    if (!/^sha256:[a-f0-9]{64}$/.test(digest)) {
      throw new TypeError(
        "semantic record fingerprint must be sha256:<64 lowercase hex chars>",
      );
    }
    this.source = source;
    this.kind = kind;
    this.ref = ref;
    this.digest = digest;
    Object.freeze(this);
  }
}

export class AuthoringSourceLocation {
  readonly path: string;
  readonly line: number | null;
  readonly column: number | null;

  constructor(
    path: string,
    line: number | null = null,
    column: number | null = null,
  ) {
    requireText(path, "authoring source path");
    if (line !== null && (!Number.isSafeInteger(line) || line < 1)) {
      throw new TypeError("authoring source line must be a positive integer");
    }
    if (column !== null && (!Number.isSafeInteger(column) || column < 1)) {
      throw new TypeError("authoring source column must be a positive integer");
    }
    this.path = path;
    this.line = line;
    this.column = column;
    Object.freeze(this);
  }
}

export class AuthoringSourceProvenance {
  readonly ref: string;
  readonly location: AuthoringSourceLocation | null;
  readonly available: boolean;

  constructor(
    ref: string,
    location: AuthoringSourceLocation | null,
    available: boolean,
  ) {
    requireText(ref, "authoring provenance ref");
    if (location !== null && !(location instanceof AuthoringSourceLocation)) {
      throw new TypeError(
        "authoring provenance location must be AuthoringSourceLocation",
      );
    }
    if (typeof available !== "boolean")
      throw new TypeError("authoring provenance available must be boolean");
    this.ref = ref;
    this.location = location;
    this.available = available;
    Object.freeze(this);
  }
}

export class ArtifactGenerationTrace {
  readonly source: string | null;
  readonly artifact: string;
  readonly path: string;
  readonly nodeIds: readonly string[];
  readonly requestedPaths: readonly string[];
  readonly materializedPaths: readonly string[];
  readonly unmaterializedPaths: readonly string[];
  readonly context: readonly ContextValueTrace[];
  readonly determinants: readonly DeterminantFingerprint[];

  constructor(
    artifact: string,
    path: string,
    nodeIds: readonly string[] = [],
    requestedPaths: readonly string[] = [],
    materializedPaths: readonly string[] = [],
    unmaterializedPaths: readonly string[] = [],
    context: readonly ContextValueTrace[] = [],
    determinants: readonly DeterminantFingerprint[] = [],
    source: string | null = null,
  ) {
    requireText(artifact, "artifact trace artifact");
    requireText(path, "artifact trace path");
    for (const value of [
      ...nodeIds,
      ...requestedPaths,
      ...materializedPaths,
      ...unmaterializedPaths,
    ]) {
      requireText(value, "artifact trace path/id");
    }
    if (
      !Array.isArray(context) ||
      context.some((item) => !(item instanceof ContextValueTrace))
    ) {
      throw new TypeError(
        "artifact trace context must be ContextValueTrace values",
      );
    }
    if (
      !Array.isArray(determinants) ||
      determinants.some((item) => !(item instanceof DeterminantFingerprint))
    ) {
      throw new TypeError(
        "artifact trace determinants must be DeterminantFingerprint values",
      );
    }
    this.source = source;
    this.artifact = artifact;
    this.path = path;
    this.nodeIds = Object.freeze([...nodeIds]);
    this.requestedPaths = Object.freeze([...requestedPaths]);
    this.materializedPaths = Object.freeze([...materializedPaths]);
    this.unmaterializedPaths = Object.freeze([...unmaterializedPaths]);
    this.context = Object.freeze([...context]);
    this.determinants = Object.freeze([...determinants]);
    Object.freeze(this);
  }
}

export class DeterminantFingerprint {
  readonly kind: DeterminantFingerprintKind;
  readonly subject: string;
  readonly digest: string;

  constructor(
    kind: DeterminantFingerprintKind,
    subject: string,
    digest: string,
  ) {
    if (
      ![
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
    ) {
      throw new TypeError("determinant fingerprint kind is invalid");
    }
    requireText(subject, "determinant fingerprint subject");
    if (!/^sha256:[a-f0-9]{64}$/.test(digest)) {
      throw new TypeError(
        "determinant fingerprint must be sha256:<64 lowercase hex chars>",
      );
    }
    this.kind = kind;
    this.subject = subject;
    this.digest = digest;
    Object.freeze(this);
  }
}

export class ReplayDigest {
  readonly kind: ReplayDigestKind;
  readonly subject: string;
  readonly digest: string;

  constructor(kind: ReplayDigestKind, subject: string, digest: string) {
    if (
      ![
        "semantic",
        "pack",
        "template-closure",
        "requirements",
        "plan",
        "context",
        "rendered",
      ].includes(kind)
    ) {
      throw new TypeError("replay digest kind is invalid");
    }
    requireText(subject, "replay digest subject");
    if (!/^sha256:[a-f0-9]{64}$/.test(digest)) {
      throw new TypeError(
        "replay digest must be sha256:<64 lowercase hex chars>",
      );
    }
    this.kind = kind;
    this.subject = subject;
    this.digest = digest;
    Object.freeze(this);
  }
}

export class GenerationMetric {
  readonly name: string;
  readonly value: number;
  readonly unit: GenerationMetricUnit;
  readonly artifact: string | null;

  constructor(
    name: string,
    value: number,
    unit: GenerationMetricUnit,
    artifact: string | null = null,
  ) {
    requireText(name, "generation metric name");
    if (typeof value !== "number" || Number.isNaN(value) || value < 0) {
      throw new TypeError(
        "generation metric value must be a non-negative number",
      );
    }
    if (!["count", "bytes", "milliseconds"].includes(unit)) {
      throw new TypeError("generation metric unit is invalid");
    }
    if (artifact !== null) requireText(artifact, "generation metric artifact");
    this.name = name;
    this.value = value;
    this.unit = unit;
    this.artifact = artifact;
    Object.freeze(this);
  }
}

export class GenerationTrace {
  readonly version: "dryv.trace/v1alpha1";
  readonly nodes: readonly GenerationTraceNode[];
  readonly artifacts: readonly ArtifactGenerationTrace[];
  readonly semanticRecords: readonly SemanticRecordFingerprint[];
  readonly authoringProvenance: readonly AuthoringSourceProvenance[];
  readonly replay: readonly ReplayDigest[];
  readonly metrics: readonly GenerationMetric[];
  readonly valuesRedacted: true;

  constructor(
    version: "dryv.trace/v1alpha1",
    nodes: readonly GenerationTraceNode[],
    artifacts: readonly ArtifactGenerationTrace[],
    semanticRecords: readonly SemanticRecordFingerprint[],
    authoringProvenance: readonly AuthoringSourceProvenance[],
    replay: readonly ReplayDigest[],
    metrics: readonly GenerationMetric[],
    valuesRedacted: true,
  ) {
    if (version !== "dryv.trace/v1alpha1")
      throw new TypeError("unsupported generation trace version");
    if (
      !Array.isArray(nodes) ||
      nodes.some((item) => !(item instanceof GenerationTraceNode))
    ) {
      throw new TypeError(
        "generation trace nodes must be GenerationTraceNode values",
      );
    }
    if (
      !Array.isArray(artifacts) ||
      artifacts.some((item) => !(item instanceof ArtifactGenerationTrace))
    ) {
      throw new TypeError(
        "generation trace artifacts must be ArtifactGenerationTrace values",
      );
    }
    if (
      !Array.isArray(semanticRecords) ||
      semanticRecords.some(
        (item) => !(item instanceof SemanticRecordFingerprint),
      )
    ) {
      throw new TypeError(
        "generation trace semanticRecords must be SemanticRecordFingerprint values",
      );
    }
    if (
      !Array.isArray(authoringProvenance) ||
      authoringProvenance.some(
        (item) => !(item instanceof AuthoringSourceProvenance),
      )
    ) {
      throw new TypeError(
        "generation trace authoringProvenance must be AuthoringSourceProvenance values",
      );
    }
    if (
      !Array.isArray(replay) ||
      replay.some((item) => !(item instanceof ReplayDigest))
    ) {
      throw new TypeError(
        "generation trace replay must be ReplayDigest values",
      );
    }
    if (
      !Array.isArray(metrics) ||
      metrics.some((item) => !(item instanceof GenerationMetric))
    ) {
      throw new TypeError(
        "generation trace metrics must be GenerationMetric values",
      );
    }
    if (valuesRedacted !== true)
      throw new TypeError("generation trace values must be redacted");
    this.version = version;
    this.nodes = Object.freeze([...nodes]);
    this.artifacts = Object.freeze([...artifacts]);
    this.semanticRecords = Object.freeze([...semanticRecords]);
    this.authoringProvenance = Object.freeze([...authoringProvenance]);
    this.replay = Object.freeze([...replay]);
    this.metrics = Object.freeze([...metrics]);
    this.valuesRedacted = valuesRedacted;
    Object.freeze(this);
  }
}

export type ChangeCauseKind =
  | "semantic-record"
  | "pack"
  | "usage"
  | "capability-binding"
  | "planning"
  | "template-resource"
  | "renderer-provider"
  | "renderer-configuration"
  | "requirements"
  | "context"
  | "rendered";
export type GeneratedEffectKind =
  | "artifact-introduced"
  | "artifact-removed"
  | "artifact-changed"
  | "path-changed"
  | "symbol-changed"
  | "generated-dependency-changed"
  | "export-changed"
  | "generated-dependent-affected";

export class GenerationEvidence {
  readonly version: "dryv.generation-evidence/v1alpha1";
  readonly trace: GenerationTrace;
  readonly artifacts: readonly PlannedArtifact[];

  constructor(
    version: "dryv.generation-evidence/v1alpha1",
    trace: GenerationTrace,
    artifacts: readonly PlannedArtifact[],
  ) {
    if (version !== "dryv.generation-evidence/v1alpha1")
      throw new TypeError("unsupported generation evidence version");
    if (!(trace instanceof GenerationTrace))
      throw new TypeError("generation evidence trace must be GenerationTrace");
    if (
      !Array.isArray(artifacts) ||
      artifacts.some((item) => !(item instanceof PlannedArtifact))
    ) {
      throw new TypeError(
        "generation evidence artifacts must be PlannedArtifact values",
      );
    }
    this.version = version;
    this.trace = trace;
    this.artifacts = Object.freeze([...artifacts]);
    Object.freeze(this);
  }
}

export class ChangeCause {
  readonly id: string;
  readonly kind: ChangeCauseKind;
  readonly subject: string;
  readonly previousDigest: string | null;
  readonly currentDigest: string | null;
  readonly affectedArtifacts: readonly string[];

  constructor(
    id: string,
    kind: ChangeCauseKind,
    subject: string,
    previousDigest: string | null,
    currentDigest: string | null,
    affectedArtifacts: readonly string[] = [],
  ) {
    requireText(id, "change cause id");
    requireText(subject, "change cause subject");
    this.id = id;
    this.kind = kind;
    this.subject = subject;
    this.previousDigest = previousDigest;
    this.currentDigest = currentDigest;
    this.affectedArtifacts = Object.freeze([...affectedArtifacts]);
    Object.freeze(this);
  }
}

export class GeneratedEffect {
  readonly id: string;
  readonly kind: GeneratedEffectKind;
  readonly artifact: string;
  readonly previousPath: string | null;
  readonly currentPath: string | null;
  readonly causes: readonly string[];

  constructor(
    id: string,
    kind: GeneratedEffectKind,
    artifact: string,
    previousPath: string | null,
    currentPath: string | null,
    causes: readonly string[] = [],
  ) {
    requireText(id, "generated effect id");
    requireText(artifact, "generated effect artifact");
    this.id = id;
    this.kind = kind;
    this.artifact = artifact;
    this.previousPath = previousPath;
    this.currentPath = currentPath;
    this.causes = Object.freeze([...causes]);
    Object.freeze(this);
  }
}

export class ChangeAnalysis {
  readonly version: "dryv.change-analysis/v1alpha1";
  readonly causes: readonly ChangeCause[];
  readonly effects: readonly GeneratedEffect[];

  constructor(
    version: "dryv.change-analysis/v1alpha1",
    causes: readonly ChangeCause[],
    effects: readonly GeneratedEffect[],
  ) {
    if (version !== "dryv.change-analysis/v1alpha1")
      throw new TypeError("unsupported change analysis version");
    this.version = version;
    this.causes = Object.freeze([...causes]);
    this.effects = Object.freeze([...effects]);
    Object.freeze(this);
  }
}

export type ActionStage = "files" | "final";

export class ActionInvocation {
  readonly argv: readonly string[];
  readonly scope: "runtime" | "dev" | null;
  readonly optional: boolean;

  constructor(
    argv: readonly string[],
    scope: "runtime" | "dev" | null = null,
    optional = false,
  ) {
    if (
      argv.length === 0 ||
      argv.some((part) => typeof part !== "string" || part.length === 0)
    ) {
      throw new TypeError("action argv must contain non-empty strings");
    }
    this.argv = Object.freeze([...argv]);
    this.scope = scope;
    this.optional = optional;
    Object.freeze(this);
  }
}

/** A resolved logical action whose exact argv is executed by the client. */
export class ResolvedAction {
  readonly id: string;
  readonly stage: ActionStage;
  readonly destination: string;
  readonly directory: string;
  readonly origins: readonly string[];
  readonly candidate: string | null;
  readonly files: readonly string[];
  readonly invocations: readonly ActionInvocation[];

  constructor(
    id: string,
    stage: ActionStage,
    destination: string,
    directory: string,
    origins: readonly string[],
    candidate: string | null,
    files: readonly string[],
    invocations: readonly ActionInvocation[],
  ) {
    requireText(id, "id");
    requireText(destination, "destination");
    requireText(directory, "directory");
    this.id = id;
    this.stage = stage;
    this.destination = destination;
    this.directory = directory;
    this.origins = Object.freeze([...origins]);
    this.candidate = candidate;
    this.files = Object.freeze([...files]);
    this.invocations = Object.freeze([...invocations]);
    Object.freeze(this);
  }
}

export class GenerationCompleted extends GenerationEventBase {
  readonly type = "generation.completed" as const;
  readonly trace: GenerationTrace | null;
  readonly evidence: GenerationEvidence | null;
  readonly changeAnalysis: ChangeAnalysis | null;
  readonly actions: readonly ResolvedAction[];
  constructor(
    requestId: string,
    trace: GenerationTrace | null = null,
    evidence: GenerationEvidence | null = null,
    changeAnalysis: ChangeAnalysis | null = null,
    actions: readonly ResolvedAction[] = [],
  ) {
    super(requestId);
    this.trace = trace;
    this.evidence = evidence;
    this.changeAnalysis = changeAnalysis;
    this.actions = Object.freeze([...actions]);
    Object.freeze(this);
  }
}

export class GenerationFailed extends GenerationEventBase {
  readonly type = "generation.failed" as const;
  readonly message: string;
  readonly trace: GenerationTrace | null;

  constructor(
    requestId: string,
    message: string,
    trace: GenerationTrace | null = null,
  ) {
    super(requestId);
    requireText(message, "message");
    this.message = message;
    this.trace = trace;
    Object.freeze(this);
  }
}

export type ApiGenerationEvent =
  | GenerationStarted
  | GenerationDiagnostic
  | ArtifactStarted
  | ArtifactChunk
  | ArtifactCompleted
  | GenerationCompleted
  | GenerationFailed;
