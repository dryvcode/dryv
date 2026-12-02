import type { CanonicalValue, DeclarationRef } from "#/contracts/foundation";
export type ExecutionValueState =
  | { readonly kind: "input" | "output"; readonly path: readonly string[] }
  | {
      readonly kind: "policy";
      readonly policy: DeclarationRef<"policy">;
      readonly name: string;
      readonly path: readonly string[];
    }
  | { readonly kind: "literal"; readonly value: CanonicalValue }
  | {
      readonly kind: "object";
      readonly fields: Readonly<Record<string, ExecutionValueState>>;
    };
export interface EventEmissionState {
  readonly event: DeclarationRef<"event">;
  readonly payload: ExecutionValueState;
}
