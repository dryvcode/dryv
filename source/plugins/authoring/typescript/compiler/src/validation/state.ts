import type { AuthorSourceLocation, AuthorState } from "@dryvcode/author";
import { CompilerError, ErrorCode } from "#/errors";

function isRecord(value: unknown): value is Record<PropertyKey, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function nonEmpty(value: unknown, field: string): string {
  if (typeof value !== "string" || !value.trim()) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must be a non-empty string`,
    );
  }
  return value;
}

function scopedName(value: string, field: string): string {
  const result = nonEmpty(value, field);
  if (result.includes(".")) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must not contain '.'`,
    );
  }
  return result;
}

function declaration(value: unknown, field: string): void {
  if (
    !isRecord(value) ||
    typeof value.identity !== "symbol" ||
    typeof value.kind !== "string"
  ) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} is not a valid declaration`,
    );
  }
}

function groupRegistry(value: unknown, field: string): void {
  if (!isRecord(value)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must be an object registry`,
    );
  }
  for (const [name, item] of Object.entries(value)) {
    if (field === "groups")
      name.split(".").forEach((part) => {
        scopedName(part, `${field} component`);
      });
    else scopedName(name, `${field} name`);
    declaration(item, `${field}.${name}`);
  }
}

function scopedRegistry(value: unknown, field: string): void {
  if (!isRecord(value)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must be a scoped object registry`,
    );
  }
  for (const [groupName, items] of Object.entries(value)) {
    groupName.split(".").forEach((part) => {
      scopedName(part, `${field} group component`);
    });
    if (!isRecord(items)) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `${field}.${groupName} must be an object registry`,
      );
    }
    for (const [name, item] of Object.entries(items)) {
      scopedName(name, `${field}.${groupName} name`);
      declaration(item, `${field}.${groupName}.${name}`);
    }
  }
}

function origin(
  value: unknown,
  field: string,
): asserts value is AuthorSourceLocation {
  if (!isRecord(value)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must be an origin object`,
    );
  }
  nonEmpty(value.path, `${field}.path`);
  if (
    value.line !== undefined &&
    (!Number.isInteger(value.line) ||
      typeof value.line !== "number" ||
      value.line < 1)
  ) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field}.line must be >= 1`,
    );
  }
  if (
    value.column !== undefined &&
    (!Number.isInteger(value.column) ||
      typeof value.column !== "number" ||
      value.column < 1)
  ) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field}.column must be >= 1`,
    );
  }
}

function flatOrigins(value: unknown, field: string): void {
  if (!isRecord(value)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must be an object`,
    );
  }
  for (const [key, item] of Object.entries(value)) {
    origin(item, `${field}.${key}`);
  }
}

function scopedOrigins(value: unknown, field: string): void {
  if (!isRecord(value)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      `${field} must be an object`,
    );
  }
  for (const [groupName, items] of Object.entries(value)) {
    if (!isRecord(items)) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `${field}.${groupName} must be an object`,
      );
    }
    for (const [key, item] of Object.entries(items)) {
      origin(item, `${field}.${groupName}.${key}`);
    }
  }
}

const scopedRegistryNames = [
  "primitives",
  "enums",
  "composites",
  "literals",
  "unions",
  "records",
  "tuples",
  "generics",
  "temporal",
  "schemas",
  "queries",
  "expressions",
  "policies",
  "failures",
  "events",
  "operations",
  "views",
  "workflows",
  "surfaces",
  "themes",
  "features",
  "applications",
] as const;

export function validateAuthorState(
  value: unknown,
): asserts value is AuthorState {
  if (!isRecord(value)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "default export snapshot must be an AuthorState object",
    );
  }
  nonEmpty(value.representationVersion, "representationVersion");
  nonEmpty(value.authorVersion, "authorVersion");
  scopedName(nonEmpty(value.key, "key"), "key");
  if (!isRecord(value.info)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "info must be an object",
    );
  }
  nonEmpty(value.info.title, "info.title");
  nonEmpty(value.info.version, "info.version");

  if (!isRecord(value.stores))
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "stores must be an object registry: the project's @dryvcode/author is older than this compiler (it describes stores as a list); update @dryvcode/author to the version that matches this Dryv checkout",
    );
  for (const [name, store] of Object.entries(value.stores)) {
    scopedName(name, "store name");
    if (!isRecord(store))
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "store definition must be an object",
      );
    if (store.description !== undefined)
      nonEmpty(store.description, "store description");
  }
  groupRegistry(value.rootApplications, "rootApplications");
  for (const app of Object.values(
    value.rootApplications as Record<string, unknown>,
  )) {
    if (!isRecord(app) || app.kind !== "application")
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "rootApplications entries must have kind application",
      );
  }

  groupRegistry(value.groups, "groups");
  for (const name of scopedRegistryNames) scopedRegistry(value[name], name);

  if (!isRecord(value.origins)) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "origins must be an object",
    );
  }
  if (value.origins.info !== undefined) {
    origin(value.origins.info, "origins.info");
  }
  flatOrigins(value.origins.groups, "origins.groups");
  for (const name of scopedRegistryNames) {
    scopedOrigins(value.origins[name], `origins.${name}`);
  }
}
