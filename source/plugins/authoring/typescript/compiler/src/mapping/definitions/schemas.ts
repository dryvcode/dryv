import type {
  DeclarationRef,
  FieldSourceInputState,
  QueryOperatorState,
  SchemaFieldRefState,
  SchemaFieldState,
  SchemaState,
  StoragePartitioningState,
  ValueTargetState,
} from "@dryvcode/author";
import { CompilerError, ErrorCode, requirePresent } from "#/errors";
import type { RegistryIndex } from "#/mapping/context/resolver";
import {
  operationPortRef,
  ref,
  semanticMetadata,
  sortedRefs,
} from "#/mapping/shared";
import { canonicalValue } from "#/mapping/values/types";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

function partitioningValue(value: StoragePartitioningState): JsonObject {
  return {
    strategy: value.strategy,
    keys: [...value.keys],
    ...(value.series === undefined
      ? {}
      : {
          series: {
            start: value.series.start,
            end: value.series.end,
            unit: value.series.unit,
            name: value.series.name,
            ...(value.series.step === undefined
              ? {}
              : { step: value.series.step }),
          },
        }),
    partitions: value.partitions.map((partition) => ({
      name: partition.name,
      bound:
        partition.bound.kind === "list"
          ? { kind: "list", values: [...partition.bound.values] }
          : partition.bound.kind === "range"
            ? {
                kind: "range",
                lower:
                  partition.bound.lower == null
                    ? null
                    : [...partition.bound.lower],
                upper:
                  partition.bound.upper == null
                    ? null
                    : [...partition.bound.upper],
              }
            : partition.bound.kind === "hash"
              ? {
                  kind: "hash",
                  modulus: partition.bound.modulus,
                  remainder: partition.bound.remainder,
                }
              : { kind: "default" },
      ...(partition.partitioning === undefined
        ? {}
        : { partitioning: partitioningValue(partition.partitioning) }),
    })),
  };
}

function canonicalQueryOperator(value: QueryOperatorState): string {
  switch (value) {
    case "equal":
    case "in":
    case "contains":
    case "between":
    case "before":
    case "after":
    case "exists":
      return value;
    case "notEqual":
      return "not-equal";
    case "notIn":
      return "not-in";
    case "startsWith":
      return "starts-with";
    case "endsWith":
      return "ends-with";
    case "greaterThan":
      return "greater-than";
    case "greaterThanOrEqual":
      return "greater-than-or-equal";
    case "lessThan":
      return "less-than";
    case "lessThanOrEqual":
      return "less-than-or-equal";
    case "isNull":
      return "is-null";
    case "isNotNull":
      return "is-not-null";
    case "notExists":
      return "not-exists";
    case "containsAny":
      return "contains-any";
    case "containsAll":
      return "contains-all";
    case "isEmpty":
      return "is-empty";
    case "isNotEmpty":
      return "is-not-empty";
  }
}

function compileTarget(
  target: ValueTargetState,
  resolver: RegistryIndex,
): JsonObject {
  if (!("identity" in target)) {
    if (target.kind === "geometry") {
      const { shape, srid, dimensions, geography } = target.geometry;
      return {
        kind: "geometry",
        geometry: {
          shape,
          srid,
          ...(geography === true ? { geography: true } : {}),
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

function compileEffectiveFieldRef(
  value: SchemaFieldRefState,
  resolver: RegistryIndex,
): JsonObject {
  return {
    $ref: resolver.pointer(value.schema, "schema"),
    field: value.field,
  };
}

function isExpressionRef(
  value: SchemaFieldState["default"],
): value is DeclarationRef<"expression"> {
  return (
    typeof value === "object" &&
    value !== null &&
    "kind" in value &&
    value.kind === "expression" &&
    "identity" in value &&
    typeof value.identity === "symbol"
  );
}

function compileQuery(
  field: SchemaFieldState,
  resolver: RegistryIndex,
): JsonObject | undefined {
  const query = field.query;
  if (query === undefined) return undefined;

  const capabilities = resolver.fieldQueryCapabilities(field.target, field);
  const allowed = new Set(capabilities.operators);
  const requested =
    query.filter === "*" ? capabilities.operators : query.filter;

  if (requested !== undefined) {
    for (const operator of requested) {
      if (!allowed.has(operator)) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `query operator ${operator} is not supported by this field target and usage`,
        );
      }
    }
  }
  if (query.sort === true && !capabilities.sortable) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "query sort is not supported by this field target",
    );
  }
  if (query.search === true && !capabilities.searchable) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "query search is only supported by string primitive properties",
    );
  }
  if (query.allowNested === true && !capabilities.nested) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "query allowNested requires a schema or composite field target",
    );
  }

  const result: Record<string, JsonValue> = {};
  if (requested !== undefined) {
    result.filter = requested.map(canonicalQueryOperator).sort();
  }
  if (query.sort === true) result.sort = true;
  if (query.search === true) result.search = true;
  if (query.allowNested === true) result.allow_nested = true;
  if (query.select !== undefined) result.select = query.select;
  return result;
}

function compileSourceInput(
  value: FieldSourceInputState,
  resolver: RegistryIndex,
): JsonObject {
  if (value.kind === "value") return { kind: "value" };
  return {
    kind: "field",
    value: compileEffectiveFieldRef(value.value, resolver),
  };
}

function compileField(
  value: SchemaFieldState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    ...compileTarget(value.target, resolver),
  };

  semanticMetadata(value, result);
  if (value.optional === true) result.optional = true;
  if (value.nullable === true) result.nullable = true;
  if (value.array !== undefined) result.array = { ...value.array };
  if ("default" in value) {
    result.default = isExpressionRef(value.default)
      ? ref(resolver.pointer(value.default, "expression"))
      : canonicalValue(requirePresent(value.default, "schema field default"));
  }
  if (value.generated !== undefined)
    result.generated = {
      expression: ref(resolver.pointer(value.generated, "expression")),
      stored: true,
    };
  if (value.mutation !== undefined) result.mutation = value.mutation;

  const query = compileQuery(value, resolver);
  if (query !== undefined) result.query = query;

  if (value.renamedFrom !== undefined) result.renamed_from = value.renamedFrom;
  if (value.copiedFrom !== undefined)
    result.copied_from = compileEffectiveFieldRef(value.copiedFrom, resolver);
  if (value.sensitive === true) result.sensitive = true;
  if (value.policy !== undefined) {
    const policy: Record<string, JsonValue> = {};
    if (value.policy.read !== undefined) {
      policy.read = ref(resolver.pointer(value.policy.read, "policy"));
    }
    if (value.policy.write !== undefined) {
      policy.write = ref(resolver.pointer(value.policy.write, "policy"));
    }
    result.policy = policy;
  }
  if (value.description !== undefined) result.description = value.description;
  if (value.relation !== undefined) {
    result.relation = {
      target: compileEffectiveFieldRef(value.relation.target, resolver),
      cardinality: value.relation.cardinality,
      ...(value.relation.description === undefined
        ? {}
        : { description: value.relation.description }),
      ...(value.relation.enforcement === undefined
        ? {}
        : { enforcement: value.relation.enforcement }),
      ...(value.relation.resolver === undefined
        ? {}
        : {
            resolver: {
              application: ref(
                resolver.pointer(
                  value.relation.resolver.application,
                  "application",
                ),
              ),
              operation: ref(
                resolver.pointer(
                  value.relation.resolver.operation,
                  "operation",
                ),
              ),
            },
          }),
      ...(value.relation.onDelete === undefined
        ? {}
        : { on_delete: value.relation.onDelete }),
      ...(value.relation.onUpdate === undefined
        ? {}
        : { on_update: value.relation.onUpdate }),
    };
  }
  if (value.deferredRelation !== undefined) {
    result.deferred_relation = {
      target: value.deferredRelation.target,
      reason: value.deferredRelation.reason,
    };
  }
  if (value.related !== undefined) {
    result.related = {
      via: compileEffectiveFieldRef(value.related.via, resolver),
      ...(value.related.inverse === undefined
        ? {}
        : {
            inverse: compileEffectiveFieldRef(value.related.inverse, resolver),
          }),
      ...(value.related.cardinality === undefined
        ? {}
        : { cardinality: value.related.cardinality }),
    };
  }
  if (value.sources !== undefined) {
    const sources: Record<string, JsonValue> = {};
    for (const name of Object.keys(value.sources).sort()) {
      const source = requirePresent(
        value.sources[name],
        `field source ${name}`,
      );
      const compiled: Record<string, JsonValue> = {
        purpose: source.purpose,
        output: operationPortRef(source.output, resolver),
      };
      if (source.inputs !== undefined) {
        compiled.inputs = source.inputs.map((binding) => ({
          target: operationPortRef(binding.target, resolver),
          source: compileSourceInput(binding.source, resolver),
        }));
      }
      sources[name] = compiled;
    }
    result.sources = sources;
  }
  return result;
}

export function compileSchema(
  value: SchemaState,
  resolver: RegistryIndex,
): JsonObject {
  const fields: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.fields)) {
    fields[key] = compileField(
      requirePresent(value.fields[key], `schema field ${key}`),
      resolver,
    );
  }

  const result: Record<string, JsonValue> = { fields };
  if (value.views !== undefined) {
    result.views = Object.fromEntries(
      Object.entries(value.views)
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([name, view]) => [
          name,
          {
            query: ref(resolver.pointer(view.query, "query")),
            ...(view.lifecycle === undefined
              ? {}
              : { lifecycle: view.lifecycle }),
            ...(view.namespace === undefined
              ? {}
              : { namespace: view.namespace }),
            ...(view.materialized ? { materialized: true } : {}),
          },
        ]),
    );
  }
  if (value.fromQuery !== undefined) {
    result.from_query = {
      query: ref(resolver.pointer(value.fromQuery.query, "query")),
      selection_path: [...value.fromQuery.selectionPath],
    };
  }
  semanticMetadata(value, result);
  if (value.feature !== undefined) {
    result.feature = ref(resolver.pointer(value.feature, "feature"));
  }
  if (value.group !== undefined) {
    result.group = ref(resolver.pointer(value.group, "group"));
  }
  if (value.description !== undefined) result.description = value.description;
  if (value.role !== undefined) result.role = value.role;
  if (value.abstract === true) result.abstract = true;
  if (value.unknownProperties !== undefined) {
    result.unknown_properties = value.unknownProperties;
  }
  if (value.unique !== undefined) {
    result.unique = value.unique.map(({ fields, failure, when }) => ({
      fields: [...fields],
      failure: ref(resolver.pointer(failure, "failure")),
      ...(when === undefined
        ? {}
        : { when: ref(resolver.pointer(when, "expression")) }),
    }));
  }
  if (value.softDelete !== undefined) {
    result.soft_delete = value.softDelete;
  }
  if (value.owner !== undefined) {
    result.owner = value.owner.map(({ field, policy, name }) =>
      policy === undefined || name === undefined
        ? { field }
        : { field, policy: ref(resolver.pointer(policy, "policy")), name },
    );
  }
  if (value.extends !== undefined) {
    result.extends = ref(resolver.pointer(value.extends, "schema"));
  }
  if (value.projection !== undefined) {
    if (value.abstract === true) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "projected schemas cannot be abstract",
      );
    }
    if (value.extends !== undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "projected schemas cannot extend another schema",
      );
    }
    if (value.facets !== undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "projected schemas cannot define schema facets",
      );
    }

    const resolvedFields = resolver.projectionFields(value.projection);
    const projectionFields: Record<string, JsonValue> = {};
    for (const name of Object.keys(resolvedFields)) {
      if (value.fields[name] !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `projection output field ${name} collides with a local schema field`,
        );
      }
      const projectionField = requirePresent(
        resolvedFields[name],
        `projection field ${name}`,
      );
      projectionFields[name] = {
        from: projectionField.from,
        ...(projectionField.optional === undefined
          ? {}
          : { optional: projectionField.optional }),
        ...(projectionField.nullable === undefined
          ? {}
          : { nullable: projectionField.nullable }),
        ...(projectionField.array === undefined
          ? {}
          : {
              array:
                projectionField.array === false
                  ? false
                  : { ...projectionField.array },
            }),
      };
    }
    result.projection = {
      source: ref(resolver.pointer(value.projection.source, "schema")),
      purpose: value.projection.purpose,
      ...(value.projection.policies === undefined
        ? {}
        : {
            policies: sortedRefs(value.projection.policies, "policy", resolver),
          }),
      fields: projectionFields,
    };
  }
  const order = [
    ...(value.projection === undefined
      ? []
      : Object.keys(resolver.projectionFields(value.projection))),
    ...Object.keys(value.fields),
  ];
  if (order.length > 1) result.field_order = order;
  if (value.facets?.storage !== undefined) {
    const storage = value.facets.storage;
    result.facets = {
      storage: {
        ...(storage.name === undefined ? {} : { name: storage.name }),
        ...(storage.renamedFrom === undefined
          ? {}
          : { renamed_from: storage.renamedFrom }),
        ...(storage.store === undefined
          ? {}
          : { store: { $ref: `#/stores/${storage.store}` } }),
        ...(storage.namespace === undefined
          ? {}
          : { namespace: storage.namespace }),
        ...(storage.hooks === undefined
          ? {}
          : {
              hooks: storage.hooks.map((hook) => ({
                ...hook,
                operation: ref(resolver.pointer(hook.operation, "operation")),
                inputs: Object.fromEntries(
                  Object.entries(hook.inputs).map(([key, value]) => [
                    key,
                    { source: value.source, path: [...(value.path ?? [])] },
                  ]),
                ),
              })),
            }),
        ...(storage.partitioning === undefined
          ? {}
          : { partitioning: partitioningValue(storage.partitioning) }),
        kind: storage.kind,
        ...(storage.primaryKey === undefined
          ? {}
          : { primary_key: [...storage.primaryKey] }),
        ...(storage.indexes === undefined
          ? {}
          : {
              indexes: storage.indexes.map((index) => ({
                ...(index.description === undefined
                  ? {}
                  : { description: index.description }),
                fields: [...index.fields],
                ...(index.unique ? { unique: true } : {}),
                ...(index.nullsNotDistinct ? { nulls_not_distinct: true } : {}),
                ...(index.method === undefined || index.method === "btree"
                  ? {}
                  : { method: index.method }),
                ...(index.operatorClass === undefined
                  ? {}
                  : { operator_class: index.operatorClass }),
                ...(index.textSearch === undefined
                  ? {}
                  : { text_search: index.textSearch }),
                ...(index.name === undefined ? {} : { name: index.name }),
                ...(index.where === undefined
                  ? {}
                  : {
                      where: ref(resolver.pointer(index.where, "expression")),
                    }),
              })),
            }),
        ...(storage.constraints === undefined
          ? {}
          : {
              constraints: storage.constraints.map((constraint) => {
                if (constraint.kind === "no-overlap") {
                  return {
                    name: constraint.name,
                    ...(constraint.description === undefined
                      ? {}
                      : { description: constraint.description }),
                    kind: constraint.kind,
                    ...(constraint.scope.length === 0
                      ? {}
                      : { scope: [...constraint.scope] }),
                    start: constraint.start,
                    end: constraint.end,
                    ...(constraint.where === undefined
                      ? {}
                      : {
                          where: ref(
                            resolver.pointer(constraint.where, "expression"),
                          ),
                        }),
                  };
                }
                if (constraint.kind === "references") {
                  return {
                    name: constraint.name,
                    ...(constraint.description === undefined
                      ? {}
                      : { description: constraint.description }),
                    kind: constraint.kind,
                    fields: [...constraint.fields],
                    target: ref(resolver.pointer(constraint.target, "schema")),
                    target_fields: [...constraint.targetFields],
                  };
                }
                if (constraint.kind === "same-as") {
                  return {
                    name: constraint.name,
                    ...(constraint.description === undefined
                      ? {}
                      : { description: constraint.description }),
                    kind: constraint.kind,
                    field: constraint.field,
                    match: [...constraint.match],
                  };
                }
                return {
                  name: constraint.name,
                  ...(constraint.description === undefined
                    ? {}
                    : { description: constraint.description }),
                  kind: constraint.kind,
                  field: constraint.field,
                };
              }),
            }),
      },
    };
  }
  if (value.invariants !== undefined && value.invariants.length > 0) {
    result.invariants = value.invariants.map((invariant) => ({
      name: invariant.name,
      ...(invariant.description === undefined
        ? {}
        : { description: invariant.description }),
      rule: ref(resolver.pointer(invariant.rule, "expression")),
      ...(invariant.message === undefined
        ? {}
        : { message: invariant.message }),
    }));
  }
  if (value.examples.length > 0) {
    result.examples = value.examples.map(canonicalValue);
  }
  return result;
}
