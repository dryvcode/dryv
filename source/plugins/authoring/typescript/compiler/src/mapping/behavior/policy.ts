import type { PolicyState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { group, ref, semanticMetadata, valueRefs } from "#/mapping/shared";

export function compilePolicy(
  value: PolicyState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {};
  group(value, resolver, result);
  semanticMetadata(value, result);
  if (value.context !== undefined) {
    const context: Record<string, JsonValue> = {};
    if (value.context.requires !== undefined) {
      context.requires = valueRefs(value.context.requires, resolver);
    }
    if (value.context.provides !== undefined) {
      context.provides = valueRefs(value.context.provides, resolver);
    }
    result.context = context;
  }
  if (value.rule !== undefined) {
    result.rule = ref(resolver.pointer(value.rule, "expression"));
  }
  if (value.decides !== undefined) {
    result.decides = ref(resolver.pointer(value.decides, "operation"));
  }
  if (value.custom === true) result.custom = true;
  if (value.includes?.length) {
    result.includes = value.includes.map((item) =>
      ref(resolver.pointer(item, "policy")),
    );
  }
  return result;
}
