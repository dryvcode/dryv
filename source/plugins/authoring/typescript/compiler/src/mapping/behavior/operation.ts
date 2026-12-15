import type { ExecutionValueState, OperationState } from "@dryvcode/author";
import { CompilerError, ErrorCode } from "#/errors";
import { compilePersistence } from "#/mapping/behavior/persistence";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { compileFacet } from "#/mapping/interfaces/facet";
import {
  group,
  operationPortRef,
  ref,
  semanticMetadata,
  valueRef,
} from "#/mapping/shared";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

function emissionValue(
  value: ExecutionValueState,
  resolver: RegistryIndex,
): JsonObject {
  switch (value.kind) {
    case "input":
    case "output":
      return { kind: value.kind, path: [...value.path] };
    case "literal":
      return { kind: value.kind, value: value.value as JsonValue };
    case "policy":
      return {
        kind: value.kind,
        policy: ref(resolver.pointer(value.policy, "policy")),
        name: value.name,
        path: [...value.path],
      };
    case "object":
      return {
        kind: value.kind,
        fields: Object.fromEntries(
          Object.entries(value.fields).map(([key, item]) => [
            key,
            emissionValue(item, resolver),
          ]),
        ),
      };
  }
}
export function compileOperation(
  value: OperationState,
  resolver: RegistryIndex,
): JsonObject {
  const execution: Record<string, JsonValue> = { mode: value.execution.mode };
  if (value.execution.timeout !== undefined) {
    execution.timeout = { seconds: value.execution.timeout.seconds };
  }
  if (value.execution.rateLimits !== undefined) {
    execution.rate_limits = value.execution.rateLimits.map((item) => ({
      key:
        "trusted" in item.key
          ? { trusted: item.key.trusted }
          : operationPortRef(item.key, resolver),
      limit: item.limit,
      window: { seconds: item.window.seconds },
    }));
  }
  if (value.execution.cache !== undefined) {
    execution.cache = { ttl: { seconds: value.execution.cache.ttl.seconds } };
  }
  if (value.execution.transaction !== undefined) {
    execution.transaction = { required: value.execution.transaction.required };
  }
  if (value.execution.retry !== undefined) {
    execution.retry = {
      max_attempts: value.execution.retry.maxAttempts,
      ...(value.execution.retry.backoff === undefined
        ? {}
        : { backoff: { seconds: value.execution.retry.backoff.seconds } }),
    };
  }
  if (value.execution.idempotency !== undefined) {
    const { key, boundary, retention } = value.execution.idempotency;
    execution.idempotency = {
      key: key === "client" ? key : operationPortRef(key, resolver),
      boundary:
        boundary === "caller"
          ? boundary
          : {
              policy: ref(resolver.pointer(boundary.policy, "policy")),
              name: boundary.name,
            },
      retention: { seconds: retention.seconds },
    };
  }
  if (value.execution.audit !== undefined) {
    execution.audit = { required: value.execution.audit.required };
  }
  execution.invalidates = value.execution.invalidates.map((item) =>
    ref(resolver.pointer(item, "operation")),
  );

  const facets: Record<string, JsonValue> = {};
  for (const kind of ["http", "websocket", "rpc", "schedule"] as const) {
    const facet = value.facets[kind];
    if (facet !== undefined) facets[kind] = compileFacet(facet, resolver);
  }

  const result: Record<string, JsonValue> = {
    ...compilePersistence(value, resolver),
    ...(value.input === undefined
      ? {}
      : {
          input: {
            ...(value.unknownProperties === undefined
              ? {}
              : { unknown_properties: value.unknownProperties }),
            ...(value.input.kind === "schema"
              ? { schema: ref(resolver.pointer(value.input.schema, "schema")) }
              : {
                  fields: value.input.fields.map((item) => ({
                    name: item.name,
                    value: valueRef(item.value, resolver),
                    ...(item.sensitive ? { sensitive: true } : {}),
                    ...(item.stream ? { stream: true } : {}),
                  })),
                }),
          },
        }),
    ...(value.output === undefined
      ? {}
      : {
          output: {
            value: valueRef(value.output.value, resolver),
            ...(value.output.array ? { array: {} } : {}),
            ...(value.output.stream ? { stream: true } : {}),
          },
        }),
    failures: value.failures.map((item) =>
      ref(resolver.pointer(item, "failure")),
    ),
    ...(value.across?.length
      ? {
          across: value.across.map((item) =>
            ref(resolver.pointer(item, "schema")),
          ),
        }
      : {}),
    ...(value.failureFields?.length
      ? {
          failure_fields: value.failureFields.map((item) => ({
            failure: ref(resolver.pointer(item.failure, "failure")),
            input: operationPortRef(item.input, resolver),
          })),
        }
      : {}),
    emits: value.emits.map((item) => ref(resolver.pointer(item, "event"))),
    ...(value.emissions?.length
      ? {
          emissions: value.emissions.map((item) => ({
            event: ref(resolver.pointer(item.event, "event")),
            payload: emissionValue(item.payload, resolver),
          })),
        }
      : {}),
    access: {
      authenticated: value.access.authenticated,
      policies: value.access.policies.map((item) =>
        "either" in item
          ? {
              either: item.either.map((member) =>
                ref(resolver.pointer(member, "policy")),
              ),
            }
          : ref(resolver.pointer(item, "policy")),
      ),
    },
    ...(value.scope === undefined
      ? {}
      : {
          scope: {
            bindings: value.scope.bindings
              .map((binding) => ({
                ...(binding.anyOf === true ? { any_of: true } : {}),
                ...(binding.through === undefined
                  ? {}
                  : {
                      through: binding.through.map((step) => ({
                        field: {
                          $ref: resolver.pointer(step.schema, "schema"),
                          field: step.field,
                        },
                        direction: "forward",
                      })),
                    }),
                target: {
                  $ref: resolver.pointer(binding.target.schema, "schema"),
                  field: binding.target.field,
                },
                source: {
                  policy: ref(
                    resolver.pointer(binding.source.policy, "policy"),
                  ),
                  name: binding.source.name,
                },
              }))
              .sort((left, right) => {
                const a = `${left.target.$ref}\u0000${left.target.field}\u0000${left.source.policy.$ref}\u0000${left.source.name}`;
                const b = `${right.target.$ref}\u0000${right.target.field}\u0000${right.source.policy.$ref}\u0000${right.source.name}`;
                return a < b ? -1 : a > b ? 1 : 0;
              }),
          },
        }),
    execution,
    facets,
  };
  if (value.query !== undefined) {
    const query = value.query;
    const parameters: Record<string, JsonValue> = {};
    for (const [name, item] of Object.entries(query.parameters)) {
      parameters[name] =
        item.kind === "input"
          ? { kind: item.kind, port: operationPortRef(item.port, resolver) }
          : {
              kind: item.kind,
              source: {
                policy: ref(resolver.pointer(item.source.policy, "policy")),
                name: item.source.name,
              },
            };
    }
    if (query.bindInputSchema) {
      const definition = resolver.queryDefinition(query.query);
      if (
        !definition.inputSchema ||
        value.input?.kind !== "schema" ||
        value.input.schema.identity !== definition.inputSchema.identity
      ) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          "queryFromInput requires the same registered schema on the operation and query",
        );
      }
      // Extra parameters (`input(schema, extra)`) are not input fields: the operation binds them itself.
      const schemaFields = new Set(
        Object.keys(resolver.effectiveSchemaFields(definition.inputSchema)),
      );
      for (const name of Object.keys(resolver.queryParameters(definition))) {
        if (!schemaFields.has(name)) continue;
        parameters[name] = {
          kind: "input",
          port: operationPortRef(
            {
              operation: { kind: "operation", identity: value.identity },
              direction: "input",
              field: name,
            },
            resolver,
          ),
        };
      }
    }
    result.query = {
      query: ref(resolver.pointer(query.query, "query")),
      parameters,
      ...(query.envelope === undefined
        ? {}
        : { envelope: { ...query.envelope } }),
      ...(query.missing === undefined
        ? {}
        : { missing: ref(resolver.pointer(query.missing, "failure")) }),
    };
  }
  if (value.role !== undefined) result.role = value.role;
  semanticMetadata(value, result);
  group(value, resolver, result);
  return result;
}
