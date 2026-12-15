import type { EventState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { group, ref, semanticMetadata, valueRef } from "#/mapping/shared";

export function compileEvent(
  value: EventState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    listeners: value.listeners.map((listener) =>
      listener.kind === "operation"
        ? {
            kind: "operation",
            operation: ref(resolver.pointer(listener.operation, "operation")),
          }
        : {
            kind: "workflow",
            workflow: ref(resolver.pointer(listener.workflow, "workflow")),
          },
    ),
  };
  group(value, resolver, result);
  if (value.delivery !== undefined) result.delivery = value.delivery;
  semanticMetadata(value, result);
  if (value.payload !== undefined) {
    result.payload = valueRef(value.payload, resolver);
  }
  return result;
}
