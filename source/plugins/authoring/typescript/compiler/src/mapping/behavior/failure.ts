import type { FailureState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { resolveTypeExpression } from "#/mapping/values/types";
import { group } from "#/mapping/shared";

export function compileFailure(
  value: FailureState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = { code: value.code };
  group(value, resolver, result);
  if (value.payload !== undefined) {
    result.payload = resolveTypeExpression(value.payload, resolver);
  }
  return result;
}
