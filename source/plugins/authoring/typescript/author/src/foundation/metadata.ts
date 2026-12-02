import type {
  AuthorSourceLocation,
  DeclarationRef,
  ExplanationKindState,
  ExplanationState,
  SemanticMetadataState,
} from "#/contracts/index";

import type { FeatureDeclaration } from "#/composition/feature";
import type { GroupDeclaration } from "#/foundation/group";

export function requireText(value: string, field: string): string {
  if (!value.trim()) throw new TypeError(`${field} must not be empty`);
  return value;
}

export function requirePresent<T>(value: T | undefined, field: string): T {
  if (value === undefined) throw new TypeError(`${field} was not registered`);
  return value;
}

export function normalizeTags(
  values: readonly string[],
  field = "tags",
): readonly string[] {
  if (values.length === 0) {
    throw new TypeError(`${field} requires at least one tag`);
  }
  const normalized = values.map((value) => requireText(value, field));
  if (new Set(normalized).size !== normalized.length) {
    throw new TypeError(`${field} must be unique`);
  }
  return [...normalized].sort();
}

export function explanation(
  kind: ExplanationKindState,
  text: string,
  field = "explanation",
): ExplanationState {
  return { kind, text: requireText(text, field) };
}

export function optionalSemanticMetadata(
  tags: readonly string[],
  explanations: readonly ExplanationState[],
): SemanticMetadataState {
  return {
    ...(tags.length === 0 ? {} : { tags: [...tags].sort() }),
    ...(explanations.length === 0
      ? {}
      : { explanations: explanations.map((value) => ({ ...value })) }),
  };
}

export function optionalOrigin(value: AuthorSourceLocation | undefined): {
  readonly origin?: AuthorSourceLocation;
} {
  return value === undefined ? {} : { origin: value };
}

export function optionalDescription(value: string | undefined): {
  readonly description?: string;
} {
  return value === undefined ? {} : { description: value };
}

/** Owner refs for feature-ownable declarations: required group plus optional feature. */
export function optionalOwner(
  group: GroupDeclaration | undefined,
  feature: FeatureDeclaration | undefined,
): {
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
} {
  return {
    ...(group === undefined ? {} : { group: group.ref() }),
    ...(feature === undefined ? {} : { feature: feature.ref() }),
  };
}

export function optionalGroup(value: GroupDeclaration | undefined): {
  readonly group?: DeclarationRef<"group">;
} {
  return value === undefined ? {} : { group: value.ref() };
}
