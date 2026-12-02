import type {
  CanonicalValue,
  TypeExpressionState,
  ValueSpecState,
} from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import { CompilerError, ErrorCode, requirePresent } from "#/errors";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { stableJson } from "#/protocol/encoding";

export function canonicalValue(value: CanonicalValue): JsonValue {
  if (
    value === null ||
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "boolean"
  ) {
    return value;
  }
  if (Array.isArray(value)) return value.map(canonicalValue);
  const result: Record<string, JsonValue> = {};
  const objectValue = value as { readonly [key: string]: CanonicalValue };
  for (const key of Object.keys(objectValue).sort()) {
    result[key] = canonicalValue(
      requirePresent(objectValue[key], `object value ${key}`),
    );
  }
  return result;
}

export function resolveUsage(
  spec: ValueSpecState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    type: resolveTypeExpression(spec.type, resolver),
    presence: spec.presence,
  };
  if ("default" in spec) {
    result.default = canonicalValue(
      requirePresent(spec.default, "value specification default"),
    );
  }
  return result;
}

export function resolveType(
  value: TypeExpressionState,
  resolver: RegistryIndex,
): JsonObject {
  return resolveTypeExpression(value, resolver);
}

export function resolveTypeExpression(
  value: TypeExpressionState,
  resolver: RegistryIndex,
): JsonObject {
  switch (value.kind) {
    case "primitive":
      return { kind: "primitive", name: value.name };
    case "reference":
      return { kind: "reference", $ref: resolver.valuePointer(value.target) };
    case "literal":
      return { kind: "literal", value: value.value };
    case "array":
      return {
        kind: "array",
        items: resolveTypeExpression(value.items, resolver),
        ...(value.length === undefined ? {} : { length: { ...value.length } }),
      };
    case "tuple":
      return {
        kind: "tuple",
        items: value.items.map((item) => resolveTypeExpression(item, resolver)),
      };
    case "record":
      return {
        kind: "record",
        keys: resolveTypeExpression(value.keys, resolver),
        values: resolveTypeExpression(value.values, resolver),
      };
    case "object": {
      const fields: Record<string, JsonValue> = {};
      for (const key of Object.keys(value.fields).sort()) {
        fields[key] = resolveTypeExpression(
          requirePresent(value.fields[key], `type field ${key}`),
          resolver,
        );
      }
      return { kind: "object", fields, required: [...value.required].sort() };
    }
    case "union": {
      const members = value.members
        .map((member) => resolveTypeExpression(member, resolver))
        .sort((a, b) => stableJson(a).localeCompare(stableJson(b)));
      if (members.length < 2) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          "union requires at least two members",
        );
      }
      for (let index = 1; index < members.length; index += 1) {
        if (
          stableJson(
            requirePresent(members[index], `tuple member ${index}`),
          ) ===
          stableJson(
            requirePresent(members[index - 1], `tuple member ${index - 1}`),
          )
        ) {
          throw new CompilerError(
            ErrorCode.REPRESENTATION_INVALID,
            "union members must be unique",
          );
        }
      }
      return { kind: "union", members };
    }
    case "parameter":
      return { kind: "parameter", name: value.parameter.name };
    case "generic":
      return {
        kind: "generic",
        $ref: resolver.pointer(value.target, "generic"),
        arguments: value.arguments.map((argument) =>
          resolveTypeExpression(argument, resolver),
        ),
      };
    case "nullable":
      return {
        kind: "nullable",
        value: resolveTypeExpression(value.value, resolver),
      };
    default: {
      const exhaustive: never = value;
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `unsupported authored type expression: ${String(exhaustive)}`,
      );
    }
  }
}
