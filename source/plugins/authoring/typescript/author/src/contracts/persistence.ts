import type { SchemaFieldRefState } from "#/contracts/definitions";
import type {
  CanonicalValue,
  DeclarationRef,
  OperationPortRefState,
} from "#/contracts/foundation";

export type AssignmentState =
  | { readonly kind: "input"; readonly port: OperationPortRefState }
  | {
      readonly kind: "policy";
      readonly policy: DeclarationRef<"policy">;
      readonly name: string;
    }
  | { readonly kind: "literal"; readonly value: CanonicalValue }
  | { readonly kind: "uuid" | "now" | "default" }
  | { readonly kind: "increment"; readonly by: number };
export interface MutationFieldState {
  readonly field: SchemaFieldRefState;
  readonly value: AssignmentState;
}
export interface MutationState {
  readonly kind: "create" | "update" | "delete" | "soft-delete";
  readonly target: DeclarationRef<"schema">;
  readonly select: readonly MutationFieldState[];
  readonly set: readonly MutationFieldState[];
  readonly returning?: DeclarationRef<"schema">;
  readonly envelope?: string;
  readonly missing?: DeclarationRef<"failure">;
  readonly onConflict?: "ignore" | "update";
  readonly onMissing?: "succeed";
}
export interface OperationCheckState {
  readonly rule: DeclarationRef<"expression">;
  readonly failure: DeclarationRef<"failure">;
}
export interface DatabaseFailureState {
  readonly kind:
    | "not-null"
    | "foreign-key"
    | "referenced"
    | "unique"
    | "check"
    | "exclusion";
  readonly failure: DeclarationRef<"failure">;
  readonly field?: SchemaFieldRefState;
  readonly constraint?: string;
}
