import type {
  CompositeFieldState,
  CompositePropertyState,
  TypeExpressionState,
} from "#/contracts/index";
import type {
  InferSchemaFields,
  SchemaFieldMap,
} from "#/definitions/schemas/field";
import { PropertyDeclarationBase } from "#/definitions/properties/base";
import type { ExpressionRef } from "#/foundation/ref";
import { requirePresent } from "#/foundation/metadata";

export class CompositePropertyDeclaration<
  TFields extends SchemaFieldMap = SchemaFieldMap,
> extends PropertyDeclarationBase<
  "composite",
  InferSchemaFields<TFields>,
  "complex"
> {
  readonly #fields: TFields;
  private _invariants: ExpressionRef<boolean>[] = [];

  constructor(fieldsValue: TFields) {
    super("composite");
    this.#fields = { ...fieldsValue } as TFields;
  }

  invariants(...values: readonly ExpressionRef<boolean>[]): this {
    this._invariants = [...values];
    return this;
  }

  toInlineTypeState(): TypeExpressionState {
    const fields: Record<string, TypeExpressionState> = {};
    const required: string[] = [];
    for (const key of Object.keys(this.#fields).sort()) {
      const field = requirePresent(this.#fields[key], `composite field ${key}`);
      fields[key] = field.toInlineTypeState();
      if (!field.isOptional()) required.push(key);
    }
    return { kind: "object", fields, required };
  }

  override toState(): CompositePropertyState {
    const mapped: Record<string, CompositeFieldState> = {};
    for (const key of Object.keys(this.#fields).sort()) {
      mapped[key] = requirePresent(
        this.#fields[key],
        `composite field ${key}`,
      ).toCompositeState();
    }
    return {
      identity: this.identity,
      kind: "composite",
      fields: mapped,
      invariants: this._invariants.map((value) => value.ref()),
      ...this.propertyMetadataState(),
    };
  }
}

export function composite<const T extends SchemaFieldMap>(
  fieldsValue: T,
): CompositePropertyDeclaration<T> {
  return new CompositePropertyDeclaration(fieldsValue);
}
