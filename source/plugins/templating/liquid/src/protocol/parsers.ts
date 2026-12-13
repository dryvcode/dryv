import type { JsonObject, JsonValue } from "./contracts.ts";

export class ProtocolError extends Error {
  override readonly name = "ProtocolError";
}

function object(value: unknown, field: string): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new ProtocolError(`${field} must be an object`);
  }
  return value as Record<string, unknown>;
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
