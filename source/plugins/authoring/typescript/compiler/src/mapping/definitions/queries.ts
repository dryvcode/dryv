import type {
  QueryColumnState,
  QueryOrderState,
  QueryPredicateState,
  QueryRelationState,
  QuerySelectionState,
  QueryState,
  SchemaFieldRefState,
} from "@dryvcode/author";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { ref, scopeState } from "#/mapping/shared";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

export function compileQuery(
  query: QueryState,
  resolver: RegistryIndex,
): JsonObject {
  if ("transaction" in query) {
    const source = (
      value: import("@dryvcode/author").TransactionValueState,
    ): JsonObject => ({
      kind: value.kind,
      ...(value.path ? { path: [...value.path] } : {}),
      ...(value.step ? { step: value.step } : {}),
      ...(value.policy
        ? {
            policy: ref(resolver.pointer(value.policy, "policy")),
            name: value.name ?? "",
          }
        : {}),
      ...(value.kind === "literal" ? { value: value.value as JsonValue } : {}),
      ...(value.fields
        ? {
            fields: Object.fromEntries(
              Object.entries(value.fields).map(([key, item]) => [
                key,
                source(item),
              ]),
            ),
          }
        : {}),
    });
    const fields = (
      values: readonly import("@dryvcode/author").TransactionFieldState[],
    ): JsonValue[] =>
      values.map((item) => ({
        field: item.field,
        value: source(item.value),
      }));
    const steps = (
      values: readonly import("@dryvcode/author").TransactionStepState[],
    ): JsonValue[] =>
      values.map((item) => ({
        name: item.name,
        kind: item.kind,
        input: source(item.input),
        ...(item.operation
          ? { operation: ref(resolver.pointer(item.operation, "operation")) }
          : {}),
        ...(item.rule
          ? { rule: ref(resolver.pointer(item.rule, "expression")) }
          : {}),
        ...(item.failure
          ? { failure: ref(resolver.pointer(item.failure, "failure")) }
          : {}),
        ...(item.target
          ? { target: ref(resolver.pointer(item.target, "schema")) }
          : {}),
        ...(item.select ? { select: fields(item.select) } : {}),
        ...(item.set ? { set: fields(item.set) } : {}),
        ...(item.scope
          ? { scope: scopeState(item.scope.bindings, resolver) }
          : {}),
        ...(item.event
          ? { event: ref(resolver.pointer(item.event, "event")) }
          : {}),
        ...(item.output
          ? { output: ref(resolver.valuePointer(item.output)) }
          : {}),
        steps: steps(item.steps ?? []),
        otherwise: steps(item.otherwise ?? []),
        recover: (item.recover ?? []).map((value) =>
          ref(resolver.pointer(value, "failure")),
        ),
      }));
    return {
      kind: "transaction",
      ...(query.group
        ? { group: ref(resolver.pointer(query.group, "group")) }
        : {}),
      ...(query.feature
        ? { feature: ref(resolver.pointer(query.feature, "feature")) }
        : {}),
      store: ref(`#/stores/${query.store}`),
      ...(query.isolation === undefined ? {} : { isolation: query.isolation }),
      read_only: query.readOnly,
      input: ref(resolver.pointer(query.inputSchema, "schema")),
      output: ref(resolver.pointer(query.outputSchema, "schema")),
      steps: steps(query.steps),
      result: source(query.result),
    };
  }
  const field = (value: SchemaFieldRefState): JsonObject => ({
    $ref: resolver.pointer(value.schema, "schema"),
    field: value.field,
  });
  const relationPath = (path: readonly QueryRelationState[]) =>
    path.map((step) => ({
      field: field(step.field),
      direction: step.direction,
    }));
  const column = (value: QueryColumnState): JsonObject => ({
    path: relationPath(value.path),
    field: field(value.field),
  });
  const ordering = (item: QueryOrderState) => ({
    column: column(item.column),
    direction: item.direction,
  });
  const predicate = (item: QueryPredicateState): JsonObject => {
    switch (item.kind) {
      case "all":
      case "any":
        return { kind: item.kind, items: item.items.map(predicate) };
      case "not":
        return { kind: item.kind, item: predicate(item.item) };
      case "null":
        return {
          kind: item.kind,
          column: column(item.column),
          is_null: item.isNull,
        };
      case "comparison":
        return {
          kind: item.kind,
          column: column(item.column),
          operator: item.operator,
          ...(item.parameter === undefined
            ? {}
            : { parameter: item.parameter }),
          ...(item.constant === undefined ? {} : { constant: item.constant }),
        };
    }
  };
  const predicates = (items: readonly QueryPredicateState[]): JsonObject[] =>
    items.map(predicate);
  function selections(
    values: Readonly<Record<string, QuerySelectionState>>,
  ): JsonObject {
    return Object.fromEntries(
      Object.entries(values).map(([name, item]) => {
        switch (item.kind) {
          case "expression":
            return [
              name,
              {
                kind: item.kind,
                rule: ref(resolver.pointer(item.rule, "expression")),
                value: ref(resolver.valuePointer(item.value)),
              },
            ];
          case "field":
            return [name, { kind: item.kind, column: column(item.column) }];
          case "related":
            return [
              name,
              {
                kind: item.kind,
                path: relationPath(item.path),
                select: selections(item.select),
                order: item.order.map(ordering),
              },
            ];
          case "count":
            return [
              name,
              {
                kind: item.kind,
                path: relationPath(item.path),
                value: ref(resolver.valuePointer(item.value)),
                where: predicates(item.where),
              },
            ];
          case "aggregate":
            return [
              name,
              {
                kind: item.kind,
                function: item.function,
                path: relationPath(item.path),
                field: field(item.field),
                value: ref(resolver.valuePointer(item.value)),
                where: predicates(item.where),
              },
            ];
          case "exists":
            return [
              name,
              {
                kind: item.kind,
                path: relationPath(item.path),
                value: ref(resolver.valuePointer(item.value)),
                where: predicates(item.where),
              },
            ];
          default:
            throw new Error("Unsupported query selection");
        }
      }),
    );
  }

  return {
    ...(query.group === undefined
      ? {}
      : { group: ref(resolver.pointer(query.group, "group")) }),
    ...(query.feature === undefined
      ? {}
      : { feature: ref(resolver.pointer(query.feature, "feature")) }),
    root: ref(resolver.pointer(query.root, "schema")),
    parameters: Object.fromEntries(
      Object.entries(resolver.queryParameters(query)).map(([name, item]) => [
        name,
        {
          value: ref(resolver.valuePointer(item.value)),
          optional: item.optional,
          ...(item.absent === undefined ? {} : { absent: item.absent }),
          ...(item.array === undefined ? {} : { array: true }),
        },
      ]),
    ),
    ...(query.includeDeleted ? { include_deleted: true } : {}),
    where: predicates(query.where),
    ...(query.rules?.length
      ? {
          rules: query.rules.map((rule) =>
            ref(resolver.pointer(rule, "expression")),
          ),
        }
      : {}),
    select: selections(query.select),
    cardinality: query.cardinality,
    order: query.order.map(ordering),
    ...(query.fullText === undefined
      ? {}
      : {
          full_text: {
            parameter: query.fullText.parameter,
            fields: query.fullText.fields.map(field),
            facets: Object.fromEntries(
              Object.entries(query.fullText.facets).map(([key, value]) => [
                key,
                field(value),
              ]),
            ),
            ...(query.fullText.sort === undefined
              ? {}
              : { sort: query.fullText.sort }),
            orders: Object.fromEntries(
              Object.entries(query.fullText.orders).map(([key, value]) => [
                key,
                value === "relevance" ? value : ordering(value),
              ]),
            ),
          },
        }),
    ...(query.page === undefined
      ? {}
      : {
          page: {
            limit: query.page.limit,
            offset: query.page.offset,
            max_limit: query.page.maxLimit,
            ...(query.page.defaultLimit === undefined
              ? {}
              : { default_limit: query.page.defaultLimit }),
          },
        }),
    ...(query.keyset === undefined
      ? {}
      : {
          keyset: {
            limit: query.keyset.limit,
            after: query.keyset.after,
            max_limit: query.keyset.maxLimit,
            ...(query.keyset.defaultLimit === undefined
              ? {}
              : { default_limit: query.keyset.defaultLimit }),
          },
        }),
    ...(query.most === undefined ? {} : { most: query.most }),
    ...(query.pages === undefined
      ? {}
      : {
          pages: {
            page: query.pages.page,
            size: query.pages.size,
            max_size: query.pages.maxSize,
            ...(query.pages.defaultSize === undefined
              ? {}
              : { default_size: query.pages.defaultSize }),
          },
        }),
    ...(query.dynamic === undefined
      ? {}
      : {
          dynamic: Object.fromEntries(
            Object.entries(query.dynamic).map(([key, value]) => [
              key,
              { parameter: value.parameter, fields: value.fields.map(field) },
            ]),
          ),
        }),
  };
}
