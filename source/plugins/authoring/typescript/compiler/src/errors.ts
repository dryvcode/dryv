export class CompilerError extends Error {
  readonly code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = "CompilerError";
    this.code = code;
  }
}

export function requirePresent<T>(value: T | undefined, pointer: string): T {
  if (value === undefined) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `required authoring value is missing at ${pointer}`,
    );
  }
  return value;
}

export const ErrorCode = {
  ENTRYPOINT_MISSING: "AUTHOR_ENTRYPOINT_MISSING",
  EXPORT_INVALID: "AUTHOR_EXPORT_INVALID",
  VERSION_UNSUPPORTED: "AUTHOR_VERSION_UNSUPPORTED",
  REPRESENTATION_UNSUPPORTED: "AUTHOR_REPRESENTATION_UNSUPPORTED",
  REFERENCE_UNREGISTERED: "AUTHOR_REFERENCE_UNREGISTERED",
  REGISTRATION_DUPLICATE: "AUTHOR_REGISTRATION_DUPLICATE",
  REPRESENTATION_INVALID: "AUTHOR_REPRESENTATION_INVALID",
  EXECUTION_FAILED: "TYPESCRIPT_AUTHORING_EXECUTION_ERROR",
  PROTOCOL_ERROR: "PROTOCOL_ERROR",
} as const;
