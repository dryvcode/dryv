import type { SurfaceState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { group } from "#/mapping/shared";

export function compileSurface(
  value: SurfaceState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = { kind: value.surfaceKind };
  group(value, resolver, result);
  return result;
}
