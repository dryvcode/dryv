import type {
  JsonObject,
  JsonValue,
  RenderFileRequest,
  SessionAttach,
  SessionClose,
  SessionOpenRequest,
  TemplateClientMessage,
  TemplatePut,
} from "./contracts.ts";

export class ProtocolError extends Error {
  override readonly name = "ProtocolError";
}

function object(value: unknown, field: string): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new ProtocolError(`${field} must be an object`);
  }
  return value as Record<string, unknown>;
}

function rejectUnknown(
  value: Readonly<Record<string, unknown>>,
  allowed: readonly string[],
  field: string,
): void {
  const known = new Set(allowed);
  const unknown = Object.keys(value).filter((key) => !known.has(key));
  if (unknown.length > 0) {
    throw new ProtocolError(
      `${field} contains unsupported fields: ${unknown.sort().join(", ")}`,
    );
  }
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new ProtocolError(`${field} must be a non-empty string`);
  }
  return value;
}

function isJsonArray(value: JsonValue): value is readonly JsonValue[] {
  return Array.isArray(value);
}

function parseJsonValue(value: unknown, field: string): JsonValue {
  if (
    value === null ||
    typeof value === "string" ||
    typeof value === "boolean"
  ) {
    return value;
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value)) {
      throw new ProtocolError(`${field} must not contain NaN or Infinity`);
    }
    return value;
  }
  if (Array.isArray(value)) {
    return Object.freeze(
      value.map((item, index) => parseJsonValue(item, `${field}[${index}]`)),
    );
  }
  const raw = object(value, field);
  const result: Record<string, JsonValue> = {};
  for (const [key, item] of Object.entries(raw)) {
    result[key] = parseJsonValue(item, `${field}.${key}`);
  }
  return Object.freeze(result);
}

export function parseJsonObject(value: unknown, field: string): JsonObject {
  const parsed = parseJsonValue(value, field);
  if (parsed === null || typeof parsed !== "object" || isJsonArray(parsed)) {
    throw new ProtocolError(`${field} must be an object`);
  }
  return parsed;
}

export function parseJsonText(raw: string, field: string): unknown {
  try {
    return JSON.parse(raw) as unknown;
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    throw new ProtocolError(`${field} contains invalid JSON: ${message}`);
  }
}

export function parseSessionOpenRequest(value: unknown): SessionOpenRequest {
  const data = object(value, "session open request");
  rejectUnknown(data, ["clientId"], "session open request");
  return Object.freeze({ clientId: text(data.clientId, "clientId") });
}

export function parseTemplateClientMessageText(
  raw: string,
): TemplateClientMessage {
  return parseTemplateClientMessage(
    parseJsonText(raw, "template protocol message"),
  );
}

export function parseTemplateClientMessage(
  value: unknown,
): TemplateClientMessage {
  const data = object(value, "template protocol message");
  const type = text(data.type, "type");

  if (type === "session.attach") {
    rejectUnknown(data, ["type", "clientId", "sessionId"], type);
    const message: SessionAttach = {
      type,
      clientId: text(data.clientId, "clientId"),
      sessionId: text(data.sessionId, "sessionId"),
    };
    return Object.freeze(message);
  }

  if (type === "session.close") {
    rejectUnknown(data, ["type", "clientId", "sessionId"], type);
    const message: SessionClose = {
      type,
      clientId: text(data.clientId, "clientId"),
      sessionId: text(data.sessionId, "sessionId"),
    };
    return Object.freeze(message);
  }

  if (type === "template.put") {
    rejectUnknown(data, ["type", "templateId", "content"], type);
    const content = data.content;
    if (typeof content !== "string") {
      throw new ProtocolError("content must be a string");
    }
    const message: TemplatePut = {
      type,
      templateId: text(data.templateId, "templateId"),
      content,
    };
    return Object.freeze(message);
  }

  if (type === "render.file") {
    rejectUnknown(
      data,
      ["type", "fileId", "templateId", "context", "configuration"],
      type,
    );
    const message: RenderFileRequest = {
      type,
      fileId: text(data.fileId, "fileId"),
      templateId: text(data.templateId, "templateId"),
      context: parseJsonObject(data.context, "context"),
      configuration: parseJsonObject(data.configuration, "configuration"),
    };
    return Object.freeze(message);
  }

  throw new ProtocolError(
    `unsupported template protocol message type: ${JSON.stringify(type)}`,
  );
}
