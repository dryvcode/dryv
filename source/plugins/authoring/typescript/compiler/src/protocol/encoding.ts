import type { CanonicalRecord, JsonValue, ServerMessage } from "./contracts.ts";
import { requirePresent } from "#/errors";

function normalize(value: JsonValue): JsonValue {
  if (Array.isArray(value)) return value.map((item) => normalize(item));
  if (value !== null && typeof value === "object") {
    const result: Record<string, JsonValue> = {};
    const objectValue = value as { readonly [key: string]: JsonValue };
    for (const key of Object.keys(objectValue).sort())
      result[key] = normalize(
        requirePresent(objectValue[key], `JSON object value ${key}`),
      );
    return result;
  }
  return value;
}

export function stableJson(value: JsonValue): string {
  return JSON.stringify(normalize(value));
}

function recordWire(
  record: CanonicalRecord,
  includeSource: boolean,
): JsonValue {
  const result: Record<string, JsonValue> = {
    kind: record.kind,
    value: record.value,
  };
  if (record.name !== undefined) result.name = record.name;
  if (includeSource && record.source !== undefined)
    result.source = record.source as unknown as JsonValue;
  return result;
}

export function encodeMessage(message: ServerMessage): string {
  return stableJson(message as unknown as JsonValue);
}

export function encodeRecordForDigest(record: CanonicalRecord): string {
  return stableJson(recordWire(record, false));
}
