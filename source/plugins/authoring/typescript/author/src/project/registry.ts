import type { DeclarationKind } from "#/contracts/index";
import type { Declaration } from "#/foundation/declaration";

export interface RegistrySpec {
  readonly groups: Declaration<"group">;
  readonly primitives: Declaration<"primitive">;
  readonly enums: Declaration<"enum">;
  readonly composites: Declaration<"composite">;
  readonly literals: Declaration<"literal">;
  readonly unions: Declaration<"union">;
  readonly records: Declaration<"record">;
  readonly tuples: Declaration<"tuple">;
  readonly generics: Declaration<"generic">;
  readonly temporal: Declaration<"temporal">;
  readonly schemas: Declaration<"schema">;
  readonly queries: Declaration<"query">;
  readonly expressions: Declaration<"expression">;
  readonly policies: Declaration<"policy">;
  readonly failures: Declaration<"failure">;
  readonly events: Declaration<"event">;
  readonly operations: Declaration<"operation">;
  readonly views: Declaration<"view">;
  readonly workflows: Declaration<"workflow">;
  readonly surfaces: Declaration<"surface">;
  readonly themes: Declaration<"theme">;
  readonly features: Declaration<"feature">;
  readonly applications: Declaration<"application">;
}

export type RegistryName = keyof RegistrySpec;
export type GroupRegistryName = Exclude<RegistryName, "groups">;
export type RegistryMap<R extends RegistryName> = Readonly<
  Record<string, RegistrySpec[R]>
>;

export const groupRegistryNames = [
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
] as const satisfies readonly GroupRegistryName[];

export const expectedKinds: Readonly<Record<RegistryName, DeclarationKind>> = {
  groups: "group",
  primitives: "primitive",
  enums: "enum",
  composites: "composite",
  literals: "literal",
  unions: "union",
  records: "record",
  tuples: "tuple",
  generics: "generic",
  temporal: "temporal",
  schemas: "schema",
  queries: "query",
  expressions: "expression",
  policies: "policy",
  failures: "failure",
  events: "event",
  operations: "operation",
  views: "view",
  workflows: "workflow",
  surfaces: "surface",
  themes: "theme",
  features: "feature",
  applications: "application",
};

export function requireKey(value: string, field: string): string {
  if (!value.trim()) throw new TypeError(`${field} must not be empty`);
  return value;
}

export function requireScopedKey(value: string, field: string): string {
  const result = requireKey(value, field);
  if (result.includes(".")) {
    throw new TypeError(`${field} must not contain '.'`);
  }
  return result;
}
