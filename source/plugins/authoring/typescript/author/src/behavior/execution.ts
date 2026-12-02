import type { CanonicalValue, ExecutionValueState } from "#/contracts/index";
import type { PolicyRef } from "#/foundation/ref";
export const eventInput = (
  ...path: readonly string[]
): ExecutionValueState => ({ kind: "input", path: [...path] });
export const eventOutput = (
  ...path: readonly string[]
): ExecutionValueState => ({ kind: "output", path: [...path] });
export const eventPolicy = (
  policy: PolicyRef,
  name: string,
  ...path: readonly string[]
): ExecutionValueState => ({
  kind: "policy",
  policy: policy.ref(),
  name,
  path: [...path],
});
export const eventLiteral = (value: CanonicalValue): ExecutionValueState => ({
  kind: "literal",
  value: structuredClone(value),
});
export const eventObject = (
  fields: Readonly<Record<string, ExecutionValueState>>,
): ExecutionValueState => ({ kind: "object", fields: { ...fields } });
