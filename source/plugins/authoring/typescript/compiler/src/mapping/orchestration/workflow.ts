import type {
  WorkflowState,
  WorkflowStepState,
  WorkflowValueSourceState,
} from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { requirePresent } from "#/errors";
import {
  group,
  ref,
  valueRef,
  workflowPortRef,
  workflowStepRef,
} from "#/mapping/shared";

function compileSource(
  value: WorkflowValueSourceState,
  resolver: RegistryIndex,
): JsonObject {
  const path = value.path?.length ? { path: [...value.path] } : {};
  switch (value.kind) {
    case "workflow-input":
      return {
        kind: "workflow-input",
        ...path,
        port: workflowPortRef(value.port, resolver),
      };
    case "step-output":
      return {
        kind: "step-output",
        ...path,
        step: workflowStepRef(value.step, resolver),
        index: value.index,
      };
    case "event-payload":
      return {
        kind: "event-payload",
        ...path,
        step: workflowStepRef(value.step, resolver),
      };
  }
}

function compileStep(
  value: WorkflowStepState,
  resolver: RegistryIndex,
): JsonObject {
  const compensation =
    "compensation" in value && value.compensation
      ? {
          compensation: {
            operation: ref(
              resolver.pointer(value.compensation.operation, "operation"),
            ),
            inputs: value.compensation.inputs.map((item) => ({
              target: item.target,
              source: compileSource(item.source, resolver),
            })),
          },
        }
      : {};
  switch (value.kind) {
    case "operation":
      return {
        kind: "operation",
        operation: ref(resolver.pointer(value.operation, "operation")),
        ...compensation,
        inputs: value.inputs.map((item) => ({
          target: item.target,
          source: compileSource(item.source, resolver),
        })),
      };
    case "workflow":
      return {
        kind: "workflow",
        workflow: ref(resolver.pointer(value.workflow, "workflow")),
        ...compensation,
        inputs: value.inputs.map((item) => ({
          target: item.target,
          source: compileSource(item.source, resolver),
        })),
      };
    case "fork":
      return { kind: "fork", join: workflowStepRef(value.join, resolver) };
    case "join":
      return {
        kind: "join",
        fork: workflowStepRef(value.fork, resolver),
        mode: value.mode,
        outputs: value.outputs.map((item) => ({
          ...item,
          value: valueRef(item.value, resolver),
        })),
        bindings: value.bindings.map((item) => ({
          branch: workflowStepRef(item.branch, resolver),
          target: item.target,
          source: compileSource(item.source, resolver),
        })),
      };
    case "wait":
      return {
        kind: "wait",
        ...(value.correlation?.length
          ? {
              correlation: value.correlation.map((item) => ({
                event_path: [...item.eventPath],
                source: compileSource(item.source, resolver),
              })),
            }
          : {}),
        event: ref(resolver.pointer(value.event, "event")),
        ...(value.timeout === undefined
          ? {}
          : { timeout: { seconds: value.timeout.seconds } }),
      };
  }
}

export function compileWorkflow(
  value: WorkflowState,
  resolver: RegistryIndex,
): JsonObject {
  const steps: Record<string, JsonValue> = {};
  for (const key of Object.keys(value.steps).sort()) {
    steps[key] = compileStep(
      requirePresent(value.steps[key], `workflow step ${key}`),
      resolver,
    );
  }

  const result: Record<string, JsonValue> = {
    ...(value.onFailure ? { on_failure: value.onFailure } : {}),
    ...(value.onCancel ? { on_cancel: value.onCancel } : {}),
    ...(value.onRaceLoss ? { on_race_loss: value.onRaceLoss } : {}),
    inputs: value.inputs.map((item) => ({
      ...(item.name === undefined ? {} : { name: item.name }),
      value: valueRef(item.value, resolver),
    })),
    outputs: value.outputs.map((item) => ({
      ...(item.name === undefined ? {} : { name: item.name }),
      value: valueRef(item.value, resolver),
    })),
    output_bindings: value.outputBindings.map((item) => ({
      target: workflowPortRef(item.target, resolver),
      source: compileSource(item.source, resolver),
    })),
    start: workflowStepRef(value.start, resolver),
    steps,
    transitions: value.transitions.map((item) => ({
      from: workflowStepRef(item.from, resolver),
      to: workflowStepRef(item.to, resolver),
      ...(item.when === undefined
        ? {}
        : { when: ref(resolver.pointer(item.when, "policy")) }),
    })),
  };
  group(value, resolver, result);
  return result;
}
