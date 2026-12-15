import type { PartState, ViewState } from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { requirePresent } from "#/errors";
import {
  group,
  operationPortRef,
  ref,
  semanticMetadata,
} from "#/mapping/shared";

function path(value: string, field: string): readonly string[] {
  const segments = value.split(".");
  if (segments.length === 0 || segments.some((segment) => !segment)) {
    throw new TypeError(`${field} contains an invalid semantic path: ${value}`);
  }
  return segments;
}

function viewContextRef(
  view: ViewState,
  name: string,
  resolver: RegistryIndex,
): JsonObject {
  if (view.context[name] === undefined) {
    throw new TypeError(`unknown view context: ${name}`);
  }
  return {
    $ref: resolver.pointer({ kind: "view", identity: view.identity }, "view"),
    context: name,
  };
}

function partMetadata(value: PartState): Record<string, JsonValue> {
  const result: Record<string, JsonValue> = {};
  if (value.description !== undefined) result.description = value.description;
  semanticMetadata(value, result);
  return result;
}

function compilePart(
  value: PartState,
  view: ViewState,
  resolver: RegistryIndex,
): JsonObject {
  switch (value.kind) {
    case "present":
      return {
        kind: "present",
        ...partMetadata(value),
        ...(value.collection === undefined
          ? {}
          : { collection: value.collection }),
        ...(value.context === undefined
          ? {}
          : {
              context: value.context.map((binding) => ({
                target: operationPortRef(binding.target, resolver),
                source: viewContextRef(view, binding.context, resolver),
              })),
            }),
        source: {
          port: operationPortRef(value.source.port, resolver),
          ...(value.source.select === undefined
            ? {}
            : {
                select: value.source.select.map((item) =>
                  path(item, "present select"),
                ),
              }),
        },
      };
    case "collect":
      return {
        kind: "collect",
        ...partMetadata(value),
        ...(value.flow === undefined ? {} : { flow: value.flow }),
        target: {
          port: operationPortRef(value.target.port, resolver),
          ...(value.target.collect === undefined
            ? {}
            : {
                collect: value.target.collect.map((item) =>
                  path(item, "collect select"),
                ),
              }),
          ...(value.target.context === undefined
            ? {}
            : {
                context: value.target.context.map((binding) => ({
                  path: path(binding.path, "collect context target"),
                  source: viewContextRef(view, binding.context, resolver),
                })),
              }),
        },
      };
    case "invoke":
      return {
        kind: "invoke",
        ...partMetadata(value),
        ...(value.emphasis === undefined ? {} : { emphasis: value.emphasis }),
        operation: ref(resolver.pointer(value.operation, "operation")),
        ...(value.context === undefined
          ? {}
          : {
              context: value.context.map((binding) => ({
                target: operationPortRef(binding.target, resolver),
                source: viewContextRef(view, binding.context, resolver),
              })),
            }),
      };
  }
}

export function compileView(
  value: ViewState,
  resolver: RegistryIndex,
): JsonObject {
  const context: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.context).sort()) {
    context[key] = ref(
      resolver.valuePointer(
        requirePresent(value.context[key], `view context ${key}`),
      ),
    );
  }

  const parts: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.parts)) {
    parts[key] = compilePart(
      requirePresent(value.parts[key], `view part ${key}`),
      value,
      resolver,
    );
  }

  const presentations: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.presentations).sort()) {
    const presentation = requirePresent(
      value.presentations[key],
      `view presentation ${key}`,
    );
    presentations[key] = {
      surface: ref(resolver.pointer(presentation.surface, "surface")),
      ...(presentation.layout === undefined
        ? {}
        : { layout: presentation.layout }),
      ...(presentation.peers === undefined
        ? {}
        : {
            peers: presentation.peers.map((peer) =>
              ref(resolver.pointer(peer, "view")),
            ),
          }),
    };
  }

  const result: Record<string, JsonValue> = {
    context,
    parts,
    presentations,
  };
  const partOrder = Object.keys(value.parts);
  if (partOrder.length > 1) result.part_order = partOrder;
  if (value.description !== undefined) result.description = value.description;
  group(value, resolver, result);
  return result;
}
