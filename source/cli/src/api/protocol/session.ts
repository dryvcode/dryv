import {
  ActivityEvent,
  type ActivityEventKind,
  type ActivityStreamKind,
  ActivityStreamRef,
  CLIENT_SESSION_PROTOCOL_VERSION,
  type ClientKind,
  ClientSessionError,
  ClientSessionOpened,
  SubscriptionOpened,
} from "#root/src/contracts/session.js";

type UnknownObject = Record<string, unknown>;

export type ClientSessionMessage =
  | { readonly type: "session.opened"; readonly opened: ClientSessionOpened }
  | { readonly type: "session.heartbeat.ack"; readonly sequence: number }
  | {
      readonly type: "subscription.opened";
      readonly subscription: SubscriptionOpened;
    }
  | { readonly type: "subscription.closed"; readonly subscriptionId: string }
  | { readonly type: "activity.event"; readonly event: ActivityEvent }
  | { readonly type: "session.error"; readonly error: ClientSessionError };

const EVENT_KINDS = new Set<ActivityEventKind>([
  "templateServer.connected",
  "templateServer.disconnected",
  "prepare.started",
  "prepare.completed",
  "prepare.failed",
  "authoring.started",
  "authoring.completed",
  "authoring.failed",
  "validate.started",
  "validate.completed",
  "validate.failed",
  "plan.started",
  "plan.completed",
  "plan.failed",
  "generation.started",
  "generation.diagnostic",
  "generation.completed",
  "generation.failed",
  "build.discarded",
]);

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

function nullableInteger(
  value: unknown,
  field: string,
  minimum = 0,
): number | null {
  if (value === null || value === undefined) return null;
  return integer(value, field, minimum);
}

function boolean(value: unknown, field: string): boolean {
  if (typeof value !== "boolean")
    throw new TypeError(`${field} must be a boolean`);
  return value;
}

function stream(value: unknown): ActivityStreamRef {
  const data = object(value, "stream");
  rejectUnknown(data, ["kind", "id"], "stream");
  const kind = text(data.kind, "stream.kind") as ActivityStreamKind;
  if (kind !== "system" && kind !== "project" && kind !== "build") {
    throw new TypeError("stream.kind must be system, project, or build");
  }
  return new ActivityStreamRef(kind, nullableText(data.id, "stream.id"));
}

function parseJson(raw: string): UnknownObject {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw) as unknown;
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    throw new TypeError(`client session returned invalid JSON: ${message}`);
  }
  return object(parsed, "client session message");
}

export function encodeClientHello(
  clientId: string,
  kind: ClientKind,
  version: string,
): string {
  return JSON.stringify({
    type: "client.hello",
    protocolVersion: CLIENT_SESSION_PROTOCOL_VERSION,
    clientId,
    kind,
    version,
  });
}

export function encodeHeartbeat(sequence: number): string {
  return JSON.stringify({ type: "session.heartbeat", sequence });
}

export function encodeSubscription(
  target: ActivityStreamRef,
  afterSequence: number | null = null,
): string {
  const payload: Record<string, unknown> = {
    type: "session.subscribe",
    stream: { kind: target.kind, id: target.id },
  };
  if (afterSequence !== null) payload.after = afterSequence;
  return JSON.stringify(payload);
}

export function encodeUnsubscribe(subscriptionId: string): string {
  return JSON.stringify({ type: "session.unsubscribe", subscriptionId });
}

export function parseClientSessionMessageText(
  raw: string,
): ClientSessionMessage {
  const data = parseJson(raw);
  const messageType = text(data.type, "type");

  if (messageType === "session.opened") {
    rejectUnknown(
      data,
      ["type", "protocolVersion", "sessionId", "heartbeat"],
      messageType,
    );
    const protocolVersion = text(data.protocolVersion, "protocolVersion");
    if (protocolVersion !== CLIENT_SESSION_PROTOCOL_VERSION) {
      throw new TypeError(
        `unsupported client session protocol version ${protocolVersion}`,
      );
    }
    const heartbeat = object(data.heartbeat, "heartbeat");
    rejectUnknown(
      heartbeat,
      ["intervalSeconds", "timeoutSeconds"],
      "heartbeat",
    );
    return {
      type: "session.opened",
      opened: new ClientSessionOpened(
        text(data.sessionId, "sessionId"),
        integer(heartbeat.intervalSeconds, "heartbeat.intervalSeconds", 1),
        integer(heartbeat.timeoutSeconds, "heartbeat.timeoutSeconds", 1),
      ),
    };
  }

  if (messageType === "session.heartbeat.ack") {
    rejectUnknown(data, ["type", "sequence"], messageType);
    return { type: messageType, sequence: integer(data.sequence, "sequence") };
  }

  if (messageType === "subscription.opened") {
    rejectUnknown(
      data,
      [
        "type",
        "subscriptionId",
        "stream",
        "currentSequence",
        "replayFrom",
        "replayTruncated",
      ],
      messageType,
    );
    return {
      type: "subscription.opened",
      subscription: new SubscriptionOpened(
        text(data.subscriptionId, "subscriptionId"),
        stream(data.stream),
        integer(data.currentSequence, "currentSequence"),
        nullableInteger(data.replayFrom, "replayFrom", 1),
        boolean(data.replayTruncated, "replayTruncated"),
      ),
    };
  }

  if (messageType === "subscription.closed") {
    rejectUnknown(data, ["type", "subscriptionId"], messageType);
    return {
      type: messageType,
      subscriptionId: text(data.subscriptionId, "subscriptionId"),
    };
  }

  if (messageType === "session.error") {
    rejectUnknown(data, ["type", "code", "message"], messageType);
    return {
      type: "session.error",
      error: new ClientSessionError(
        text(data.code, "code"),
        text(data.message, "message"),
      ),
    };
  }

  if (messageType === "activity.event") {
    rejectUnknown(
      data,
      [
        "type",
        "eventId",
        "stream",
        "sequence",
        "kind",
        "requestId",
        "buildId",
        "projectSessionId",
        "actorClientSessionId",
        "state",
        "message",
        "artifactCount",
        "recordCount",
        "serverName",
        "serverUrl",
      ],
      messageType,
    );
    const kind = text(data.kind, "kind") as ActivityEventKind;
    if (!EVENT_KINDS.has(kind))
      throw new TypeError(`unsupported activity event kind ${kind}`);
    return {
      type: "activity.event",
      event: new ActivityEvent({
        eventId: text(data.eventId, "eventId"),
        stream: stream(data.stream),
        sequence: integer(data.sequence, "sequence", 1),
        kind,
        requestId: nullableText(data.requestId, "requestId"),
        buildId: nullableText(data.buildId, "buildId"),
        projectSessionId: nullableText(
          data.projectSessionId,
          "projectSessionId",
        ),
        actorClientSessionId: nullableText(
          data.actorClientSessionId,
          "actorClientSessionId",
        ),
        state: nullableText(data.state, "state"),
        message: nullableText(data.message, "message"),
        artifactCount: nullableInteger(data.artifactCount, "artifactCount"),
        recordCount: nullableInteger(data.recordCount, "recordCount"),
        serverName: nullableText(data.serverName, "serverName"),
        serverUrl: nullableText(data.serverUrl, "serverUrl"),
      }),
    };
  }

  throw new TypeError(`unsupported client session message ${messageType}`);
}
