import type {
  CanonicalValue,
  LengthConstraintState,
  PresenceState,
  TypeExpressionState,
  ValueSpecState,
} from "#/contracts/index";
import { requirePresent } from "#/foundation/metadata";

export type SpecMap = Readonly<Record<string, TypeSpec<unknown>>>;
export type InferSpec<T> = T extends TypeSpec<infer V> ? V : never;
export type InferSpecMap<T extends SpecMap> = {
  readonly [K in keyof T]: InferSpec<T[K]>;
};

export class TypeSpec<T> {
  readonly #type: TypeExpressionState;
  private readonly _presence: PresenceState;
  private readonly _default: CanonicalValue | undefined;
  declare readonly __type?: T;

  constructor(
    type: TypeExpressionState,
    usage: {
      readonly presence?: PresenceState;
      readonly default?: CanonicalValue;
    } = {},
  ) {
    this.#type = type;
    this._presence = usage.presence ?? "required";
    this._default = usage.default;
  }

  toTypeState(): TypeExpressionState {
    if (this._presence !== "required" || this._default !== undefined) {
      throw new TypeError(
        "value usage modifiers are not valid in a pure type position",
      );
    }
    return this.#type;
  }

  toState(): ValueSpecState {
    return {
      type: this.#type,
      presence: this._presence,
      ...(this._default === undefined ? {} : { default: this._default }),
    };
  }

  required(): TypeSpec<Exclude<T, undefined>> {
    return new TypeSpec<Exclude<T, undefined>>(this.#type, {
      presence: "required",
      ...(this._default === undefined ? {} : { default: this._default }),
    });
  }

  optional(): TypeSpec<T | undefined> {
    return new TypeSpec<T | undefined>(this.#type, {
      presence: "optional",
      ...(this._default === undefined ? {} : { default: this._default }),
    });
  }

  inheritPresence(): TypeSpec<T> {
    return new TypeSpec<T>(this.#type, {
      presence: "inherit",
      ...(this._default === undefined ? {} : { default: this._default }),
    });
  }

  nullable(): TypeSpec<T | null> {
    if (this.#type.kind === "nullable") {
      return this as unknown as TypeSpec<T | null>;
    }
    return new TypeSpec<T | null>(
      { kind: "nullable", value: this.#type },
      {
        presence: this._presence,
        ...(this._default === undefined ? {} : { default: this._default }),
      },
    );
  }

  array(length?: LengthConstraintState): TypeSpec<readonly T[]> {
    return new TypeSpec<readonly T[]>(
      {
        kind: "array",
        items: this.#type,
        ...(length === undefined ? {} : { length: { ...length } }),
      },
      {
        presence: this._presence,
        ...(this._default === undefined ? {} : { default: this._default }),
      },
    );
  }

  default(value: CanonicalValue): TypeSpec<T> {
    return new TypeSpec<T>(this.#type, {
      presence: this._presence,
      default: value,
    });
  }
}

export function mapSpecs(
  values: SpecMap,
): Record<string, ReturnType<TypeSpec<unknown>["toState"]>> {
  const mapped: Record<string, ReturnType<TypeSpec<unknown>["toState"]>> = {};
  for (const key of Object.keys(values).sort()) {
    mapped[key] = requirePresent(
      values[key],
      `value specification ${key}`,
    ).toState();
  }
  return mapped;
}
