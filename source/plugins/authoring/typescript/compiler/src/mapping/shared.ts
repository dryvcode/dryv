import type {
  DeclarationKind,
  DeclarationRef,
  OperationScopeBindingState,
  OperationPortRefState,
  ScopeFacetsState,
  SemanticMetadataState,
  ValueRefState,
  ValueTargetRef,
  WorkflowPortRefState,
  WorkflowStepRefState,
} from "@dryvcode/author";
import { requirePresent } from "#/errors";
import type { RegistryIndex } from "#/mapping/context/resolver";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

export function ref(value: string): JsonObject {
  return { $ref: value };
}

export function valueRef(
  value: ValueRefState,
  resolver: RegistryIndex,
): JsonObject {
  return ref(resolver.valuePointer(value));
}

export function operationPortRef(
  value: OperationPortRefState,
  resolver: RegistryIndex,
): JsonObject {
  resolver.assertOperationPort(value);
  return {
    $ref: resolver.pointer(value.operation, "operation"),
    direction: value.direction,
    ...(value.field === undefined ? {} : { field: value.field }),
    ...(value.path === undefined ? {} : { path: [...value.path] }),
  };
}

export function workflowPortRef(
  value: WorkflowPortRefState,
  resolver: RegistryIndex,
): JsonObject {
  resolver.assertWorkflowPort(value);
  return {
    $ref: resolver.pointer(value.workflow, "workflow"),
    direction: value.direction,
    index: value.index,
  };
}

export function workflowStepRef(
  value: WorkflowStepRefState,
  resolver: RegistryIndex,
): JsonObject {
  resolver.assertWorkflowStep(value);
  return {
    $ref: resolver.pointer(value.workflow, "workflow"),
    step: value.step,
  };
}

export function semanticMetadata(
  value: SemanticMetadataState,
  result: Record<string, JsonValue>,
): void {
  if (value.tags !== undefined) {
    result.tags = [...value.tags].sort();
  }
  if (value.explanations !== undefined) {
    result.explanations = value.explanations.map((item) => ({
      kind: item.kind,
      text: item.text,
    }));
  }
}

export function group(
  value: SemanticMetadataState & {
    readonly group?: DeclarationRef<"group">;
    readonly feature?: DeclarationRef<"feature">;
    readonly description?: string;
    readonly role?: string;
  },
  resolver: RegistryIndex,
  result?: Record<string, JsonValue>,
): JsonObject | undefined {
  const groupRef =
    value.group === undefined
      ? undefined
      : ref(resolver.pointer(value.group, "group"));
  if (result !== undefined) {
    if (groupRef !== undefined) result.group = groupRef;
    if (value.feature !== undefined) {
      result.feature = ref(resolver.pointer(value.feature, "feature"));
    }
    if (value.description !== undefined) result.description = value.description;
    if (value.role !== undefined) result.role = value.role;
    semanticMetadata(value, result);
  }
  return groupRef;
}

export function scopeFacets(
  value: ScopeFacetsState | undefined,
): JsonObject | undefined {
  if (value === undefined) return undefined;
  if (value.http === undefined && value.storage === undefined) return undefined;
  return {
    ...(value.http === undefined ? {} : { http: { root: value.http.root } }),
    ...(value.storage === undefined
      ? {}
      : {
          storage: {
            ...(value.storage.namespace === undefined
              ? {}
              : { namespace: value.storage.namespace }),
            ...(value.storage.store === undefined
              ? {}
              : { store: { $ref: `#/stores/${value.storage.store}` } }),
          },
        }),
  };
}

export function sortedRefs(
  values: readonly DeclarationRef[],
  expected: DeclarationKind,
  resolver: RegistryIndex,
): JsonObject[] {
  return values
    .map((value) => ref(resolver.pointer(value, expected)))
    .sort((a, b) => String(a.$ref).localeCompare(String(b.$ref)));
}

export function valueRefs(
  values: Readonly<Record<string, ValueTargetRef>>,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {};
  for (const key of Object.keys(values).sort()) {
    result[key] = ref(
      resolver.valuePointer(requirePresent(values[key], `value ${key}`)),
    );
  }
  return result;
}

export function scopeState(
  bindings: readonly OperationScopeBindingState[],
  resolver: RegistryIndex,
): JsonObject {
  const mapped = bindings.map((binding) => ({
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
      policy: ref(resolver.pointer(binding.source.policy, "policy")),
      name: binding.source.name,
    },
  }));
  const key = (item: (typeof mapped)[number]) =>
    `${item.target.$ref}\u0000${item.target.field}\u0000${item.source.policy.$ref}\u0000${item.source.name}`;
  return {
    bindings: mapped.sort((left, right) => {
      const a = key(left);
      const b = key(right);
      return a < b ? -1 : a > b ? 1 : 0;
    }),
  };
}
