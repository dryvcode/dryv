import type {
  SemanticMetadataState,
  WorkflowRoleState,
} from "#/contracts/foundation";
import type {
  AuthorSourceLocation,
  DeclarationRef,
  WorkflowPortRefState,
  WorkflowStepRefState,
  ValuePortState,
} from "#/contracts/foundation";
import type { DurationState } from "#/contracts/behavior";

export type WorkflowValueSourceState = { readonly path?: readonly string[] } & (
  | {
      readonly kind: "workflow-input";
      readonly port: WorkflowPortRefState;
    }
  | {
      readonly kind: "step-output";
      readonly step: WorkflowStepRefState;
      readonly index: number;
    }
  | {
      readonly kind: "event-payload";
      readonly step: WorkflowStepRefState;
    }
);

export interface StepInputBindingState {
  readonly target: number;
  readonly source: WorkflowValueSourceState;
}

export interface WorkflowOutputBindingState {
  readonly target: WorkflowPortRefState;
  readonly source: WorkflowValueSourceState;
}

export type WorkflowStepState =
  | {
      readonly kind: "operation";
      readonly compensation?: StepCompensationState;
      readonly operation: DeclarationRef<"operation">;
      readonly inputs: readonly StepInputBindingState[];
    }
  | {
      readonly kind: "workflow";
      readonly compensation?: StepCompensationState;
      readonly workflow: DeclarationRef<"workflow">;
      readonly inputs: readonly StepInputBindingState[];
    }
  | {
      readonly kind: "wait";
      readonly event: DeclarationRef<"event">;
      readonly timeout?: DurationState;
      readonly correlation?: readonly {
        readonly eventPath: readonly string[];
        readonly source: WorkflowValueSourceState;
      }[];
    }
  | { readonly kind: "fork"; readonly join: WorkflowStepRefState }
  | {
      readonly kind: "join";
      readonly fork: WorkflowStepRefState;
      readonly mode: "all" | "first-success";
      readonly outputs: readonly ValuePortState[];
      readonly bindings: readonly {
        readonly branch: WorkflowStepRefState;
        readonly target: number;
        readonly source: WorkflowValueSourceState;
      }[];
    };

export interface WorkflowTransitionState {
  readonly from: WorkflowStepRefState;
  readonly to: WorkflowStepRefState;
  readonly when?: DeclarationRef<"policy">;
}

export interface WorkflowState extends SemanticMetadataState {
  readonly onFailure?: "park" | "compensate";
  readonly onCancel?: "cancel" | "compensate";
  readonly onRaceLoss?: "retain" | "compensate";
  readonly role?: WorkflowRoleState;
  readonly identity: symbol;
  readonly kind: "workflow";
  readonly description?: string;
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly inputs: readonly ValuePortState[];
  readonly outputs: readonly ValuePortState[];
  readonly outputBindings: readonly WorkflowOutputBindingState[];
  readonly start: WorkflowStepRefState;
  readonly steps: Readonly<Record<string, WorkflowStepState>>;
  readonly transitions: readonly WorkflowTransitionState[];
  readonly origin?: AuthorSourceLocation;
}

export interface StepCompensationState {
  readonly operation: DeclarationRef<"operation">;
  readonly inputs: readonly StepInputBindingState[];
}
