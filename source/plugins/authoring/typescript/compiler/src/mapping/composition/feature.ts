import type { FeatureState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { ref, semanticMetadata } from "#/mapping/shared";

/** Features carry only their owning Group; declarations name the Feature they belong to. */
export function compileFeature(
  value: FeatureState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    group: ref(resolver.pointer(value.group, "group")),
  };
  if (value.description !== undefined) result.description = value.description;
  semanticMetadata(value, result);
  return result;
}
