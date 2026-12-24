import type {
  CanonicalScalar,
  LiteralPropertyState,
  RecordPropertyState,
  TuplePropertyState,
  TypeExpressionState,
  UnionPropertyState,
} from "#/contracts/index";
import { PropertyDeclarationBase } from "#/definitions/properties/base";
import { requirePresent, requireText } from "#/foundation/metadata";

export class LiteralPropertyDeclaration<
  const T extends CanonicalScalar | null,
> extends PropertyDeclarationBase<"literal", T, "scalar"> {
  readonly #value: T;

  constructor(value: T) {
    super("literal");
    this.#value = value;
  }

  expressionState(): TypeExpressionState {
    return { kind: "literal", value: this.#value };
  }

  override toState(): LiteralPropertyState {
    return {
      identity: this.identity,
      kind: "literal",
      value: this.#value,
      ...this.propertyMetadataState(),
    };
  }
}

export class UnionPropertyDeclaration<
  T = unknown,
> extends PropertyDeclarationBase<"union", T, "complex"> {
  readonly #discriminant: string;
  readonly #representation: "internal" | "adjacent" | undefined;
  readonly #members: Readonly<Record<string, TypeExpressionState>>;

  constructor(
    discriminant: string,
    members: Readonly<Record<string, TypeExpressionState>>,
    representation?: "internal" | "adjacent",
  ) {
    super("union");
    this.#representation = representation;
    this.#discriminant = requireText(discriminant, "union discriminant");
    const names = Object.keys(members);
    if (names.length < 2) {
      throw new TypeError("union requires at least two named members");
    }
    for (const name of names) requireText(name, "union member name");
    this.#members = Object.fromEntries(
      names
        .sort()
        .map(
          (name) =>
            [
              name,
              requirePresent(members[name], `union member ${name}`),
            ] as const,
        ),
    );
  }

  expressionState(): TypeExpressionState {
    return {
      kind: "union",
      members: Object.keys(this.#members)
        .sort()
        .map((name) =>
          requirePresent(this.#members[name], `union member ${name}`),
        ),
    };
  }

  override toState(): UnionPropertyState {
    return {
      identity: this.identity,
      kind: "union",
      discriminant: this.#discriminant,
      ...(this.#representation !== undefined
        ? { representation: this.#representation }
        : {}),
      members: { ...this.#members },
      ...this.propertyMetadataState(),
    };
  }
}

export class RecordPropertyDeclaration<
  V = unknown,
> extends PropertyDeclarationBase<
  "record",
  Readonly<Record<string, V>>,
  "complex"
> {
  readonly #keys: TypeExpressionState;
  readonly #values: TypeExpressionState;

  constructor(keys: TypeExpressionState, values: TypeExpressionState) {
    super("record");
    this.#keys = keys;
    this.#values = values;
  }

  expressionState(): TypeExpressionState {
    return { kind: "record", keys: this.#keys, values: this.#values };
  }

  override toState(): RecordPropertyState {
    return {
      identity: this.identity,
      kind: "record",
      keys: this.#keys,
      values: this.#values,
      ...this.propertyMetadataState(),
    };
  }
}

export class TuplePropertyDeclaration<
  T extends readonly unknown[] = readonly unknown[],
> extends PropertyDeclarationBase<"tuple", T, "complex"> {
  readonly #items: readonly TypeExpressionState[];

  constructor(items: readonly TypeExpressionState[]) {
    super("tuple");
    if (items.length === 0) {
      throw new TypeError("tuple requires at least one item");
    }
    this.#items = [...items];
  }

  expressionState(): TypeExpressionState {
    return { kind: "tuple", items: [...this.#items] };
  }

  override toState(): TuplePropertyState {
    return {
      identity: this.identity,
      kind: "tuple",
      items: [...this.#items],
      ...this.propertyMetadataState(),
    };
  }
}
