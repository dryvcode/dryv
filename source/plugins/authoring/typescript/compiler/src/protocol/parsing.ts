import { CompilerError, ErrorCode } from "#/errors";
import type {
  CancelRequest,
  ClientMessage,
  CompileRequest,
} from "./contracts.ts";

function object(value: unknown, field: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new CompilerError(
      ErrorCode.PROTOCOL_ERROR,
      `${field} must be an object`,
    );
  }
  return value as Record<string, unknown>;
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || !value.trim()) {
    throw new CompilerError(
      ErrorCode.PROTOCOL_ERROR,
      `${field} must be a non-empty string`,
    );
  }
  return value;
}

function strings(value: unknown, field: string): readonly string[] {
  if (!Array.isArray(value)) {
    throw new CompilerError(
      ErrorCode.PROTOCOL_ERROR,
      `${field} must be an array`,
    );
  }
  const result = value.map((item) => text(item, `${field}[]`));
  if (new Set(result).size !== result.length) {
    throw new CompilerError(
      ErrorCode.PROTOCOL_ERROR,
      `${field} must not contain duplicates`,
    );
  }
  return result;
}

function rejectUnknown(
  value: Record<string, unknown>,
  allowed: readonly string[],
  field: string,
): void {
  const known = new Set(allowed);
  const extras = Object.keys(value)
    .filter((key) => !known.has(key))
    .sort();
  if (extras.length) {
    throw new CompilerError(
      ErrorCode.PROTOCOL_ERROR,
      `${field} contains unsupported fields: ${extras.join(", ")}`,
    );
  }
}

export function parseClientMessage(raw: string): ClientMessage {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw) as unknown;
  } catch {
    throw new CompilerError(
      ErrorCode.PROTOCOL_ERROR,
      "authoring protocol message must be valid JSON",
    );
  }
  const value = object(parsed, "authoring protocol message");
  const type = text(value.type, "type");
  if (type === "compile-request") {
    rejectUnknown(
      value,
      [
        "type",
        "session_id",
        "entrypoint",
        "protocol_versions",
        "runtime_ir_versions",
        "batch_size",
      ],
      "compile request",
    );
    const batchSize = value.batch_size === undefined ? 64 : value.batch_size;
    if (
      !Number.isInteger(batchSize) ||
      typeof batchSize !== "number" ||
      batchSize < 1 ||
      batchSize > 4096
    ) {
      throw new CompilerError(
        ErrorCode.PROTOCOL_ERROR,
        "batch_size must be an integer between 1 and 4096",
      );
    }
    const result: CompileRequest = {
      type: "compile-request",
      session_id: text(value.session_id, "session_id"),
      entrypoint: text(value.entrypoint, "entrypoint"),
      protocol_versions: strings(value.protocol_versions, "protocol_versions"),
      runtime_ir_versions: strings(
        value.runtime_ir_versions,
        "runtime_ir_versions",
      ),
      batch_size: batchSize,
    };
    return result;
  }
  if (type === "cancel-request") {
    rejectUnknown(value, ["type", "session_id"], "cancel request");
    const result: CancelRequest = {
      type: "cancel-request",
      session_id: text(value.session_id, "session_id"),
    };
    return result;
  }
  throw new CompilerError(
    ErrorCode.PROTOCOL_ERROR,
    `unsupported authoring protocol message type: ${type}`,
  );
}
