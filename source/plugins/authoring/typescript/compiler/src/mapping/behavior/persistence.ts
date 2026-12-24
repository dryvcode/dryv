import type {
  AssignmentState,
  MutationFieldState,
  OperationState,
} from "@dryvcode/author";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { operationPortRef, ref } from "#/mapping/shared";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

export function compilePersistence(
  value: OperationState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {};
  const field = (item: MutationFieldState): JsonObject => ({
    field: {
      $ref: resolver.pointer(item.field.schema, "schema"),
      field: item.field.field,
    },
    value: assignment(item.value),
  });
  function assignment(item: AssignmentState): JsonObject {
    switch (item.kind) {
      case "input":
        return { kind: item.kind, port: operationPortRef(item.port, resolver) };
      case "policy":
        return {
          kind: item.kind,
          policy: ref(resolver.pointer(item.policy, "policy")),
          name: item.name,
        };
      case "literal":
        return { kind: item.kind, value: item.value as JsonValue };
      case "increment":
        return { kind: item.kind, by: item.by };
      default:
        return { kind: item.kind };
    }
  }
  if (value.mutation !== undefined) {
    const mutation = value.mutation;
    result.mutation = {
      kind: mutation.kind,
      target: ref(resolver.pointer(mutation.target, "schema")),
      select: mutation.select.map(field),
      set: mutation.set.map(field),
      ...(mutation.returning === undefined
        ? {}
        : { returning: ref(resolver.pointer(mutation.returning, "schema")) }),
      ...(mutation.envelope === undefined
        ? {}
        : { envelope: mutation.envelope }),
      ...(mutation.onConflict === undefined
        ? {}
        : { on_conflict: mutation.onConflict }),
      ...(mutation.onMissing === undefined
        ? {}
        : { on_missing: mutation.onMissing }),
      ...(mutation.missing === undefined
        ? {}
        : { missing: ref(resolver.pointer(mutation.missing, "failure")) }),
    };
  }
  if (value.checks !== undefined)
    result.checks = value.checks.map((item) => ({
      rule: ref(resolver.pointer(item.rule, "expression")),
      failure: ref(resolver.pointer(item.failure, "failure")),
    }));
  if (value.effects !== undefined)
    result.effects = {
      reads: value.effects.reads.map((name) => ({ $ref: `#/stores/${name}` })),
      writes: value.effects.writes.map((name) => ({
        $ref: `#/stores/${name}`,
      })),
      external: value.effects.external,
      transaction: value.effects.transaction,
    };
  if (value.databaseFailures !== undefined)
    result.database_failures = value.databaseFailures.map((item) => ({
      kind: item.kind,
      failure: ref(resolver.pointer(item.failure, "failure")),
      ...(item.field === undefined
        ? {}
        : {
            field: {
              $ref: resolver.pointer(item.field.schema, "schema"),
              field: item.field.field,
            },
          }),
      ...(item.constraint === undefined ? {} : { constraint: item.constraint }),
    }));
  return result;
}
