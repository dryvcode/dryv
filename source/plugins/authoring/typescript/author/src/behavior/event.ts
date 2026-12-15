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
} from "#/contracts/index";
import type { EventState } from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import type {
  InferValueRef,
  OperationRef,
  ValueRef,
  WorkflowRef,
} from "#/foundation/ref";
import {
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  requireText,
} from "#/foundation/metadata";

export class EventDeclaration<TPayload = never> extends Declaration<"event"> {
  declare readonly __payload?: TPayload;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  private _role?: EventRoleState;
  private _payload?: ValueRef;
  private _delivery?: EventDeliveryState;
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
