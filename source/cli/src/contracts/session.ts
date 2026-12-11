export const CLIENT_SESSION_PROTOCOL_VERSION =
  "dryv.client-session/v1alpha1" as const;

export type ClientKind = "CLI" | "VSCODE" | "WEB" | "AGENT" | "OTHER";
export type ActivityStreamKind = "system" | "project" | "build";
export type ActivityEventKind =
  | "templateServer.connected"
  | "templateServer.disconnected"
  | "prepare.started"
  | "prepare.completed"
  | "prepare.failed"
  | "authoring.started"
  | "authoring.completed"
  | "authoring.failed"
  | "validate.started"
  | "validate.completed"
  | "validate.failed"
  | "plan.started"
  | "plan.completed"
  | "plan.failed"
  | "generation.started"
  | "generation.diagnostic"
  | "generation.completed"
  | "generation.failed"
  | "build.discarded";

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
  const url = new URL(value);
  if (!protocols.includes(url.protocol)) {
    throw new TypeError(`${field} must use ${protocols.join(" or ")}`);
  }
}

export class ActivityStreamRef {
  readonly kind: ActivityStreamKind;
  readonly id: string | null;

  constructor(kind: ActivityStreamKind, id: string | null = null) {
    if (kind !== "system" && kind !== "project" && kind !== "build") {
      throw new TypeError(
        "activity stream kind must be system, project, or build",
      );
    }
    if (kind === "system") {
      if (id !== null)
        throw new TypeError("system activity stream must not have an id");
    } else {
      if (id === null)
        throw new TypeError(`${kind} activity stream requires an id`);
      requireText(id, "activity stream id");
    }
    this.kind = kind;
    this.id = id;
    Object.freeze(this);
  }
}

export class ApiClientSessionInfo {
  readonly protocolVersion: typeof CLIENT_SESSION_PROTOCOL_VERSION;
  readonly websocketUrl: string;
  readonly heartbeatIntervalSeconds: number;
  readonly heartbeatTimeoutSeconds: number;
  readonly streams: readonly ActivityStreamKind[];

  constructor(
    websocketUrl: string,
    heartbeatIntervalSeconds: number,
    heartbeatTimeoutSeconds: number,
    streams: readonly ActivityStreamKind[],
    protocolVersion: typeof CLIENT_SESSION_PROTOCOL_VERSION = CLIENT_SESSION_PROTOCOL_VERSION,
  ) {
    if (protocolVersion !== CLIENT_SESSION_PROTOCOL_VERSION) {
      throw new TypeError(
        `unsupported client session protocol version ${protocolVersion}`,
      );
    }
    requireUrl(websocketUrl, "client session websocketUrl", ["ws:", "wss:"]);
    if (
      !Number.isInteger(heartbeatIntervalSeconds) ||
      heartbeatIntervalSeconds <= 0
    ) {
      throw new TypeError(
        "heartbeatIntervalSeconds must be a positive integer",
      );
    }
    if (
      !Number.isInteger(heartbeatTimeoutSeconds) ||
      heartbeatTimeoutSeconds <= heartbeatIntervalSeconds
    ) {
      throw new TypeError(
        "heartbeatTimeoutSeconds must exceed heartbeat interval",
      );
    }
    if (streams.length === 0)
      throw new TypeError("client session streams must not be empty");
    this.protocolVersion = protocolVersion;
    this.websocketUrl = websocketUrl;
    this.heartbeatIntervalSeconds = heartbeatIntervalSeconds;
    this.heartbeatTimeoutSeconds = heartbeatTimeoutSeconds;
    this.streams = Object.freeze([...streams]);
    Object.freeze(this);
  }
}

export class ClientSessionOpened {
  readonly sessionId: string;
  readonly heartbeatIntervalSeconds: number;
  readonly heartbeatTimeoutSeconds: number;

  constructor(
    sessionId: string,
    heartbeatIntervalSeconds: number,
    heartbeatTimeoutSeconds: number,
  ) {
    requireText(sessionId, "sessionId");
    if (
      !Number.isInteger(heartbeatIntervalSeconds) ||
      heartbeatIntervalSeconds <= 0
    ) {
      throw new TypeError("heartbeat interval must be positive");
    }
    if (
      !Number.isInteger(heartbeatTimeoutSeconds) ||
      heartbeatTimeoutSeconds <= heartbeatIntervalSeconds
    ) {
      throw new TypeError("heartbeat timeout must exceed interval");
    }
    this.sessionId = sessionId;
    this.heartbeatIntervalSeconds = heartbeatIntervalSeconds;
    this.heartbeatTimeoutSeconds = heartbeatTimeoutSeconds;
    Object.freeze(this);
  }
}

export class SubscriptionOpened {
  readonly subscriptionId: string;
  readonly stream: ActivityStreamRef;
  readonly currentSequence: number;
  readonly replayFrom: number | null;
  readonly replayTruncated: boolean;

  constructor(
    subscriptionId: string,
    stream: ActivityStreamRef,
    currentSequence: number,
    replayFrom: number | null,
    replayTruncated: boolean,
  ) {
    requireText(subscriptionId, "subscriptionId");
    if (!Number.isInteger(currentSequence) || currentSequence < 0) {
      throw new TypeError("currentSequence must not be negative");
    }
    if (
      replayFrom !== null &&
      (!Number.isInteger(replayFrom) || replayFrom < 1)
    ) {
      throw new TypeError("replayFrom must be positive when provided");
    }
    this.subscriptionId = subscriptionId;
    this.stream = stream;
    this.currentSequence = currentSequence;
    this.replayFrom = replayFrom;
    this.replayTruncated = replayTruncated;
    Object.freeze(this);
  }
}

export class ActivityEvent {
  readonly eventId: string;
  readonly stream: ActivityStreamRef;
  readonly sequence: number;
  readonly kind: ActivityEventKind;
  readonly requestId: string | null;
  readonly buildId: string | null;
  readonly projectSessionId: string | null;
  readonly actorClientSessionId: string | null;
  readonly state: string | null;
  readonly message: string | null;
  readonly artifactCount: number | null;
  readonly recordCount: number | null;
  readonly serverName: string | null;
  readonly serverUrl: string | null;

  constructor(args: {
    eventId: string;
    stream: ActivityStreamRef;
    sequence: number;
    kind: ActivityEventKind;
    requestId?: string | null;
    buildId?: string | null;
    projectSessionId?: string | null;
    actorClientSessionId?: string | null;
    state?: string | null;
    message?: string | null;
    artifactCount?: number | null;
    recordCount?: number | null;
    serverName?: string | null;
    serverUrl?: string | null;
  }) {
    requireText(args.eventId, "eventId");
    if (!Number.isInteger(args.sequence) || args.sequence < 1) {
      throw new TypeError("activity sequence must be positive");
    }
    this.eventId = args.eventId;
    this.stream = args.stream;
    this.sequence = args.sequence;
    this.kind = args.kind;
    this.requestId = args.requestId ?? null;
    this.buildId = args.buildId ?? null;
    this.projectSessionId = args.projectSessionId ?? null;
    this.actorClientSessionId = args.actorClientSessionId ?? null;
    this.state = args.state ?? null;
    this.message = args.message ?? null;
    this.artifactCount = args.artifactCount ?? null;
    this.recordCount = args.recordCount ?? null;
    this.serverName = args.serverName ?? null;
    this.serverUrl = args.serverUrl ?? null;
    Object.freeze(this);
  }
}

export class ClientSessionError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = "ClientSessionError";
    requireText(code, "code");
    requireText(message, "message");
    this.code = code;
  }
}
