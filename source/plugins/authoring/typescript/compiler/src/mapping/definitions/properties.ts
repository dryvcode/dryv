import type {
  AuthorState,
  CompositePropertyState,
  EnumPropertyState,
  GenericPropertyState,
  LiteralPropertyState,
  PrimitivePropertyState,
  PropertyDefinitionMetadataState,
  RecordPropertyState,
  TemporalPropertyState,
  TuplePropertyState,
  UnionPropertyState,
  ValueTargetState,
} from "@dryvcode/author";
import { requirePresent } from "#/errors";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { group, ref } from "#/mapping/shared";
import { compileTemporalProperty } from "#/mapping/values/temporal";
import { canonicalValue, resolveType } from "#/mapping/values/types";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

function definitionMetadata(
  value: {
    readonly examples: readonly import("@dryvcode/author").CanonicalValue[];
  },
  result: Record<string, JsonValue>,
): void {
  if (value.examples.length > 0) {
    result.examples = value.examples.map(canonicalValue);
  }
}

function propertyMetadata(
  value: PropertyDefinitionMetadataState,
  resolver: RegistryIndex,
  result: Record<string, JsonValue>,
): void {
  group(value, resolver, result);
  if (value.description !== undefined) result.description = value.description;
  definitionMetadata(value, result);
  if (value.deprecated !== undefined) {
    const deprecated: Record<string, JsonValue> = {
      since: value.deprecated.since,
      reason: value.deprecated.reason,
    };
    if (value.deprecated.replacedBy !== undefined) {
      deprecated.replaced_by = {
        $ref: resolver.pointer(
          value.deprecated.replacedBy,
          value.deprecated.replacedBy.kind,
        ),
      };
    }
    result.deprecated = deprecated;
  }
  if (value.removed) result.removed = true;
}

function compileFieldTarget(
  target: ValueTargetState,
  resolver: RegistryIndex,
): JsonObject {
  if (!("identity" in target)) {
    if (target.kind === "geometry") {
      const { shape, srid, dimensions } = target.geometry;
      return {
        kind: "geometry",
        geometry: {
          shape,
          srid,
          ...(dimensions === undefined || dimensions === "xy"
            ? {}
            : { dimensions }),
        },
      };
    }
    return { kind: target.kind };
  }
  return {
    kind: target.kind === "schema" ? "schema" : "property",
    $ref: resolver.valuePointer(target),
  };
}

export function compilePrimitive(
  value: PrimitivePropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = { type: value.type };
  if (value.type === "string") {
    result.kind = value.primitiveKind;
    if (value.format !== undefined) result.format = value.format;
    if (value.length !== undefined) result.length = { ...value.length };
    if (value.pattern !== undefined) {
      const pattern: Record<string, JsonValue> = {};
      for (const key of ["match", "starts", "ends", "allow", "deny"] as const) {
        const entries = value.pattern[key];
        if (entries !== undefined) pattern[key] = [...entries];
      }
      result.pattern = pattern;
    }
  } else if (value.type === "file") {
    result.media_types = [...value.mediaTypes];
    if (value.maxBytes !== undefined) result.max_bytes = value.maxBytes;
  } else if (value.type === "json") {
    if (value.document !== undefined) {
      result.document = { $ref: resolver.valuePointer(value.document) };
    }
  } else if (value.type === "number") {
    result.kind = value.primitiveKind;
    if (value.format !== undefined) result.format = value.format;
    if (value.range !== undefined) result.range = { ...value.range };
    if (value.multipleOf !== undefined) result.multiple_of = value.multipleOf;
    if (value.bits !== undefined) result.bits = value.bits;
    if (value.unsigned !== undefined) result.unsigned = value.unsigned;
    if (value.precision !== undefined) result.precision = value.precision;
    if (value.scale !== undefined) result.scale = value.scale;
    if (value.currency !== undefined) result.currency = value.currency;
    if (value.minorUnits) result.minor_units = true;
  }
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileTemporal(
  value: TemporalPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const result = {
    ...compileTemporalProperty(value, resolver),
  } as Record<string, JsonValue>;
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileEnum(
  value: EnumPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const values: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.values).sort()) {
    const member = requirePresent(value.values[key], `enum member ${key}`);
    const memberResult: Record<string, JsonValue> = {
      value: canonicalValue(member.value),
    };
    if (member.title !== undefined) memberResult.title = member.title;
    if (member.description !== undefined) {
      memberResult.description = member.description;
    }
    values[key] = memberResult;
  }
  const result: Record<string, JsonValue> = {
    values,
    ordered: value.ordered,
  };
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileComposite(
  value: CompositePropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const fields: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.fields).sort()) {
    const field = requirePresent(value.fields[key], `composite field ${key}`);
    fields[key] = {
      ...compileFieldTarget(field.target, resolver),
      ...(field.optional === true ? { optional: true } : {}),
      ...(field.nullable === true ? { nullable: true } : {}),
      ...(field.array === undefined ? {} : { array: { ...field.array } }),
      ...(field.tags === undefined ? {} : { tags: [...field.tags].sort() }),
      ...(field.notes === undefined
        ? {}
        : {
            notes: field.notes.map((value) => ({
              kind: value.kind,
              text: value.text,
            })),
          }),
    };
  }
  const result: Record<string, JsonValue> = {
    fields,
    invariants: value.invariants.map((invariant) =>
      ref(resolver.pointer(invariant, "expression")),
    ),
  };
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileLiteral(
  value: LiteralPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    value: canonicalValue(value.value),
  };
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileUnion(
  value: UnionPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const members: Record<string, JsonValue> = {};
  for (const name of Object.keys(value.members).sort()) {
    members[name] = resolveType(
      requirePresent(value.members[name], `union member ${name}`),
      resolver,
    );
  }
  const result: Record<string, JsonValue> = {
    discriminant: value.discriminant,
    ...(value.representation !== undefined
      ? { representation: value.representation }
      : {}),
    members,
  };
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileRecord(
  value: RecordPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    keys: resolveType(value.keys, resolver),
    values: resolveType(value.values, resolver),
  };
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileTuple(
  value: TuplePropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    items: value.items.map((item) => resolveType(item, resolver)),
  };
  propertyMetadata(value, resolver, result);
  return result;
}

export function compileGeneric(
  value: GenericPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  if (value.genericKind === "definition") {
    const result: Record<string, JsonValue> = {
      kind: "definition",
      parameters: value.parameters.map((parameter) => ({
        name: parameter.name,
        ...(parameter.description === undefined
          ? {}
          : { description: parameter.description }),
      })),
      value: resolveType(value.value, resolver),
    };
    propertyMetadata(value, resolver, result);
    return result;
  }

  resolver.assertGenericApplication(value.target, value.arguments.length);
  const result: Record<string, JsonValue> = {
    kind: "application",
    $ref: resolver.pointer(value.target, "generic"),
    arguments: value.arguments.map((argument) =>
      resolveType(argument, resolver),
    ),
  };
  propertyMetadata(value, resolver, result);
  return result;
}

function compileScoped<T>(
  values: Readonly<Record<string, Readonly<Record<string, T>>>>,
  compile: (value: T) => JsonObject,
): Readonly<Record<string, JsonObject>> {
  const result: Record<string, JsonObject> = {};
  for (const groupName of Object.keys(values).sort()) {
    const groupValues = requirePresent(
      values[groupName],
      `property registry ${groupName}`,
    );
    for (const localName of Object.keys(groupValues).sort()) {
      result[`${groupName}.${localName}`] = compile(
        requirePresent(
          groupValues[localName],
          `property ${groupName}.${localName}`,
        ),
      );
    }
  }
  return result;
}

export function compileProperties(
  state: AuthorState,
  resolver: RegistryIndex,
): {
  readonly primitives: Readonly<Record<string, JsonObject>>;
  readonly enums: Readonly<Record<string, JsonObject>>;
  readonly composites: Readonly<Record<string, JsonObject>>;
  readonly literals: Readonly<Record<string, JsonObject>>;
  readonly unions: Readonly<Record<string, JsonObject>>;
  readonly records: Readonly<Record<string, JsonObject>>;
  readonly tuples: Readonly<Record<string, JsonObject>>;
  readonly generics: Readonly<Record<string, JsonObject>>;
  readonly temporal: Readonly<Record<string, JsonObject>>;
} {
  return {
    primitives: compileScoped(state.primitives, (value) =>
      compilePrimitive(value, resolver),
    ),
    enums: compileScoped(state.enums, (value) => compileEnum(value, resolver)),
    composites: compileScoped(state.composites, (value) =>
      compileComposite(value, resolver),
    ),
    literals: compileScoped(state.literals, (value) =>
      compileLiteral(value, resolver),
    ),
    unions: compileScoped(state.unions, (value) =>
      compileUnion(value, resolver),
    ),
    records: compileScoped(state.records, (value) =>
      compileRecord(value, resolver),
    ),
    tuples: compileScoped(state.tuples, (value) =>
      compileTuple(value, resolver),
    ),
    generics: compileScoped(state.generics, (value) =>
      compileGeneric(value, resolver),
    ),
    temporal: compileScoped(state.temporal, (value) =>
      compileTemporal(value, resolver),
    ),
  };
}
