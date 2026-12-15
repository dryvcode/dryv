import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type {
  ExplanationKindState,
  ExplanationState,
  EventRoleState,
  EventDeliveryState,
  LiveDeliveryState,
} from "#/contracts/index";
import type { EventState } from "#/contracts/index";
import { scopeBindingStates } from "#/behavior/scope";
import type {
  EitherPolicies,
  OperationScopeBindingInput,
} from "#/behavior/operation";
import { Declaration } from "#/foundation/declaration";
import type {
  InferValueRef,
  OperationRef,
  PolicyRef,
  ValueRef,
  WorkflowRef,
} from "#/foundation/ref";
import {
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  requireText,
} from "#/foundation/metadata";

export interface LiveDeliveryInput {
  readonly path: string;
  readonly policies: readonly (PolicyRef | EitherPolicies)[];
  readonly scope?: readonly OperationScopeBindingInput[];
  readonly across?: true;
}

export class EventDeclaration<TPayload = never> extends Declaration<"event"> {
  declare readonly __payload?: TPayload;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  private _role?: EventRoleState;
  private _payload?: ValueRef;
  private _delivery?: EventDeliveryState;
  private _live?: LiveDeliveryState;
  private _listeners: (OperationRef | WorkflowRef)[] = [];

  constructor() {
    super("event");
  }

  description(value: string): this {
    this._description = requireText(value, "event description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "explanation"));
    return this;
  }

  role(value: EventRoleState): this {
    this._role = value;
    return this;
  }

  /** At-least-once is kept with the change and retried; at-most-once is tried once. */
  delivery(value: EventDeliveryState): this {
    this._delivery = value;
    return this;
  }

  /**
   * Stream to subscribers who pass the policies, before every delivery. State `scope` to limit
   * each to their own events, or `across` to send every event to all who pass.
   */
  live(value: LiveDeliveryInput): this {
    if (value.policies.length === 0)
      throw new TypeError("live delivery requires a policy");
    if ((value.scope === undefined) === (value.across !== true))
      throw new TypeError(
        "live delivery states exactly one of scope and across",
      );
    this._live = {
      path: requireText(value.path, "live delivery path"),
      policies: value.policies.map((item) =>
        "either" in item
          ? { either: item.either.map((member) => member.ref()) }
          : item.ref(),
      ),
      ...(value.scope === undefined
        ? { across: true as const }
        : { scope: scopeBindingStates(value.scope) }),
    };
    return this;
  }

  payload<V extends ValueRef>(value: V): EventDeclaration<InferValueRef<V>> {
    this._payload = value;
    return this as unknown as EventDeclaration<InferValueRef<V>>;
  }

  listeners(...values: readonly (OperationRef | WorkflowRef)[]): this {
    this._listeners = [...values];
    return this;
  }

  override toState(): EventState {
    return {
      identity: this.identity,
      kind: "event",
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...(this._role === undefined ? {} : { role: this._role }),
      ...(this._payload === undefined ? {} : { payload: this._payload.ref() }),
      ...(this._delivery === undefined ? {} : { delivery: this._delivery }),
      ...(this._live === undefined ? {} : { live: this._live }),
      listeners: this._listeners.map((value) =>
        value.kind === "operation"
          ? { kind: "operation" as const, operation: value.ref() }
          : { kind: "workflow" as const, workflow: value.ref() },
      ),
      ...optionalDescription(this._description),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
    };
  }
}

export function event(): EventDeclaration {
  return new EventDeclaration();
}
