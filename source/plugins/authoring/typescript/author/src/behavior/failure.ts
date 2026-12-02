import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type { ExplanationKindState, ExplanationState } from "#/contracts/index";
import type { FailureState } from "#/contracts/index";
import type { TypeSpec } from "#/definitions/types/spec";
import { Declaration } from "#/foundation/declaration";
import {
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  requireText,
} from "#/foundation/metadata";

export class FailureDeclaration extends Declaration<"failure"> {
  readonly #code: string;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  private _payload?: TypeSpec<unknown>;

  constructor(code: string) {
    super("failure");
    this.#code = requireText(code, "failure code");
  }

  description(value: string): this {
    this._description = requireText(value, "failure description");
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

  payload<T>(value: TypeSpec<T>): this {
    this._payload = value;
    return this;
  }

  override toState(): FailureState {
    return {
      identity: this.identity,
      kind: "failure",
      ...optionalSemanticMetadata(this._tags, this._explanations),
      code: this.#code,
      ...(this._payload === undefined
        ? {}
        : { payload: this._payload.toTypeState() }),
      ...optionalDescription(this._description),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
    };
  }
}

export function failure(code: string): FailureDeclaration {
  return new FailureDeclaration(code);
}
