import type {
  AuthorSourceLocation,
  CanonicalValue,
  DeclarationRef,
  SemanticMetadataState,
} from "#/contracts/foundation";
import type { TemporalDurationState } from "#/contracts/definitions";

export type ComparisonOperatorState =
  | "equal"
  | "not-equal"
  | "less-than"
  | "less-than-or-equal"
  | "greater-than"
  | "greater-than-or-equal";

export type ArithmeticOperatorState =
  | "add"
  | "subtract"
  | "multiply"
  | "divide";

export type LogicalOperatorState = "and" | "or";

export type TemporalFunctionState =
  | "now"
  | "in-time-zone"
  | "date"
  | "time"
  | "date-time"
  | "instant"
  | "year-month";

export type SpatialFunction = "envelope" | "centroid" | "area";

export type ExpressionValueState =
  | DeclarationRef<"expression">
  | { readonly value: CanonicalValue }
  | { readonly context: string; readonly path: readonly string[] }
  | { readonly duration: TemporalDurationState }
  | {
      readonly operator: ComparisonOperatorState;
      readonly left: ExpressionValueState;
      readonly right: ExpressionValueState;
    }
  | {
      readonly operator: ArithmeticOperatorState | LogicalOperatorState;
      readonly values: readonly ExpressionValueState[];
    }
  | { readonly operator: "not"; readonly value: ExpressionValueState }
  | { readonly function: "now" }
  | { readonly function: SpatialFunction; readonly field: string }
  | {
      readonly function: "in-time-zone";
      readonly value: ExpressionValueState;
      readonly timeZone: string;
    }
  | {
      readonly function: Exclude<TemporalFunctionState, "now" | "in-time-zone">;
      readonly value: ExpressionValueState;
    };

/** A named, owned expression declaration (decision 0011). */
export interface ExpressionState extends SemanticMetadataState {
  readonly identity: symbol;
  readonly kind: "expression";
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly description?: string;
  readonly value: ExpressionValueState;
  readonly origin?: AuthorSourceLocation;
}
