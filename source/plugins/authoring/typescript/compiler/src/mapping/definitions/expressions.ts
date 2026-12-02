import type { ExpressionState, ExpressionValueState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { canonicalValue } from "#/mapping/values/types";
import { group, ref, semanticMetadata } from "#/mapping/shared";

function compileValue(
  value: ExpressionValueState,
  resolver: RegistryIndex,
): JsonValue {
  if ("identity" in value) {
    return ref(resolver.pointer(value, "expression"));
  }
  if ("context" in value) {
    return { context: value.context, path: [...value.path] };
  }
  if ("duration" in value) {
    return { duration: { ...value.duration } };
  }
  if ("operator" in value) {
    if ("values" in value) {
      return {
        operator: value.operator,
        values: value.values.map((item) => compileValue(item, resolver)),
      };
    }
    if (value.operator === "not") {
      return { operator: "not", value: compileValue(value.value, resolver) };
    }
    return {
      operator: value.operator,
      left: compileValue(value.left, resolver),
      right: compileValue(value.right, resolver),
    };
  }
  if ("function" in value) {
    if ("field" in value)
      return { function: value.function, field: value.field };
    if (value.function === "now") return { function: "now" };
    if (value.function === "in-time-zone") {
      return {
        function: "in-time-zone",
        value: compileValue(value.value, resolver),
        time_zone: value.timeZone,
      };
    }
    return {
      function: value.function,
      value: compileValue(value.value, resolver),
    };
  }
  return { value: canonicalValue(value.value) };
}

export function compileExpression(
  value: ExpressionState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {};
  group(value, resolver, result);
  semanticMetadata(value, result);
  result.value = compileValue(value.value, resolver);
  return result;
}
