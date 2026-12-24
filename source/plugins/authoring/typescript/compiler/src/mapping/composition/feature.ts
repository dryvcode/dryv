import type { FeatureState } from "@dryvcode/author";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { ref, semanticMetadata } from "#/mapping/shared";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

/** Organizational scope leaves the owning group and reference unchanged. */
export function compileFeature(
  value: FeatureState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    group: ref(resolver.pointer(value.group, "group")),
  };
  if (value.moduleScope !== undefined) result.module_scope = value.moduleScope;
  if (value.description !== undefined) result.description = value.description;
  semanticMetadata(value, result);
  return result;
}
