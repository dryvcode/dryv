import type { ApplicationState } from "@dryvcode/author";
import type { RegistryIndex } from "#/mapping/context/resolver";
import {
  group,
  scopeFacets,
  semanticMetadata,
  sortedRefs,
} from "#/mapping/shared";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

export function compileApplication(
  value: ApplicationState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    groups: sortedRefs(value.groups, "group", resolver),
    policies: sortedRefs(value.policies, "policy", resolver),
    surfaces: sortedRefs(value.surfaces, "surface", resolver),
  };
  if (value.execution !== undefined)
    result.execution = {
      store: { $ref: `#/stores/${value.execution.store}` },
      workflows: sortedRefs(value.execution.workflows, "workflow", resolver),
    };
  if (value.stores.length > 0)
    result.stores = value.stores.map((access) => ({
      store: { $ref: `#/stores/${access.store}` },
      read: access.read,
      write: access.write,
    }));
  if (value.provides.length > 0)
    result.provides = sortedRefs(value.provides, "operation", resolver);
  if (value.relays)
    result.relays = value.relays
      .map((relay) => ({
        application: {
          $ref: resolver.pointer(relay.application, "application"),
        },
        operation: { $ref: resolver.pointer(relay.operation, "operation") },
        policies: relay.policies.map((item) => ({
          $ref: resolver.pointer(item, "policy"),
        })),
      }))
      .sort((left, right) =>
        left.operation.$ref.localeCompare(right.operation.$ref),
      );
  if (value.consumes.length > 0)
    result.consumes = value.consumes
      .map((connection) => ({
        application: {
          $ref: resolver.pointer(connection.application, "application"),
        },
        operation: {
          $ref: resolver.pointer(connection.operation, "operation"),
        },
      }))
      .sort((a, b) =>
        (a.application.$ref + a.operation.$ref).localeCompare(
          b.application.$ref + b.operation.$ref,
        ),
      );
  if (Object.keys(value.destinations).length > 0) {
    result.destinations = Object.fromEntries(
      Object.entries(value.destinations)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, destination]) => [
          name,
          {
            view: { $ref: resolver.pointer(destination.view, "view") },
            ...(destination.presentation === undefined
              ? {}
              : { presentation: destination.presentation }),
          },
        ]),
    );
  }
  if (Object.keys(value.transitions).length > 0) {
    result.transitions = Object.fromEntries(
      Object.entries(value.transitions)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, transition]) => [
          name,
          {
            from: transition.from,
            to: transition.to,
            ...(transition.operation === undefined
              ? {}
              : {
                  operation: {
                    $ref: resolver.pointer(transition.operation, "operation"),
                  },
                }),
            kind: transition.kind,
          },
        ]),
    );
  }
  if (value.theme !== undefined) {
    result.theme = { $ref: resolver.pointer(value.theme, "theme") };
  }
  const facets = scopeFacets(value.facets);
  if (facets !== undefined) result.facets = facets;
  group(value, resolver, result);
  semanticMetadata(value, result);
  return result;
}
