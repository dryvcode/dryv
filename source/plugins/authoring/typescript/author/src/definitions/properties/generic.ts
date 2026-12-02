import type {
  GenericApplicationPropertyState,
  GenericDefinitionPropertyState,
  TypeExpressionState,
} from "#/contracts/index";
import type { TypeParameter } from "#/definitions/types/parameter";
import type { PropertyRef } from "#/foundation/ref";
import { PropertyDeclarationBase } from "#/definitions/properties/base";

abstract class GenericPropertyDeclarationBase<
  T,
> extends PropertyDeclarationBase<"generic", T, "complex"> {
  protected constructor() {
    super("generic");
  }
}

export class GenericDefinitionPropertyDeclaration<
  T = unknown,
> extends GenericPropertyDeclarationBase<T> {
  readonly #parameters: readonly TypeParameter[];
  readonly #value: TypeExpressionState;

  constructor(
    parameters: readonly TypeParameter[],
    value: TypeExpressionState,
  ) {
    super();
    if (parameters.length === 0) {
      throw new TypeError("generic definitions require at least one parameter");
    }
    this.#parameters = [...parameters];
    this.#value = value;
  }

  parameterCount(): number {
    return this.#parameters.length;
  }

  bodyExpressionState(): TypeExpressionState {
    return this.#value;
  }

  override toState(): GenericDefinitionPropertyState {
    return {
      identity: this.identity,
      kind: "generic",
      genericKind: "definition",
      parameters: this.#parameters.map((value) => value.toState()),
      value: this.#value,
      ...this.propertyMetadataState(),
    };
  }
}

export class GenericApplicationPropertyDeclaration<
  T = unknown,
> extends GenericPropertyDeclarationBase<T> {
  readonly #target: PropertyRef<"generic", unknown, "complex">;
  readonly #arguments: readonly TypeExpressionState[];

  constructor(
    target: PropertyRef<"generic", unknown, "complex">,
    arguments_: readonly TypeExpressionState[],
  ) {
    super();
    this.#target = target;
    this.#arguments = [...arguments_];
  }

  expressionState(): TypeExpressionState {
    return {
      kind: "generic",
      target: this.#target.ref(),
      arguments: [...this.#arguments],
    };
  }

  override toState(): GenericApplicationPropertyState {
    return {
      identity: this.identity,
      kind: "generic",
      genericKind: "application",
      target: this.#target.ref(),
      arguments: [...this.#arguments],
      ...this.propertyMetadataState(),
    };
  }
}
