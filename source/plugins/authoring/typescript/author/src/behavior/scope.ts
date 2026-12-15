import type { OperationScopeBindingInput } from "#/behavior/operation";
import type { OperationScopeBindingState } from "#/contracts/index";

export function scopeBindingStates(
  bindings: readonly OperationScopeBindingInput[],
): OperationScopeBindingState[] {
  if (bindings.length === 0)
    throw new TypeError("operation scope requires at least one binding");
  return bindings.map((binding) => {
    if (!binding.source.name.trim())
      throw new TypeError("scope value name must not be empty");
    return {
      ...(binding.through === undefined
        ? {}
        : { through: binding.through.map((step) => step.toState()) }),
      ...(binding.anyOf === true ? { anyOf: true as const } : {}),
      target: binding.target.toState(),
      source: {
        policy: binding.source.policy.ref(),
        name: binding.source.name,
      },
    };
  });
}
