import type {
  CanonicalScalar,
  LengthConstraintState,
  PrimitiveTypeName,
  PropertyDeclarationKind,
  QueryDomain,
  TypeExpressionState,
  ValueTargetRef,
} from "#/contracts/index";
import { requirePresent } from "#/foundation/metadata";
import type {
  InferRefFields,
  PropertyRef,
  RefFieldMap,
  SchemaRef,
} from "#/foundation/ref";
import type { TypeParameter } from "#/definitions/types/parameter";
import {
  TypeSpec,
  type InferSpec,
  type InferSpecMap,
  type SpecMap,
} from "#/definitions/types/spec";

export function string(): TypeSpec<string> {
  return new TypeSpec<string>({ kind: "primitive", name: "string" });
}

export function number(): TypeSpec<number> {
  return new TypeSpec<number>({ kind: "primitive", name: "number" });
}

export function boolean(): TypeSpec<boolean> {
  return new TypeSpec<boolean>({ kind: "primitive", name: "boolean" });
}

export function literal<const T extends CanonicalScalar | null>(
  value: T,
): TypeSpec<T> {
  return new TypeSpec<T>({ kind: "literal", value });
}

export function list<T>(
  value: TypeSpec<T>,
  length?: LengthConstraintState,
): TypeSpec<readonly T[]> {
  return value.array(length);
}

export const array = list;

export function optional<T>(value: TypeSpec<T>): TypeSpec<T | undefined> {
  return value.optional();
}

export function required<T>(
  value: TypeSpec<T>,
): TypeSpec<Exclude<T, undefined>> {
  return value.required();
}

export function nullable<T>(value: TypeSpec<T>): TypeSpec<T | null> {
  return value.nullable();
}

export function tupleOf<const T extends readonly TypeSpec<unknown>[]>(
  ...items: T
): TypeSpec<{ readonly [K in keyof T]: InferSpec<T[K]> }> {
  return new TypeSpec({
    kind: "tuple",
    items: items.map((item) => item.toTypeState()),
  }) as TypeSpec<{ readonly [K in keyof T]: InferSpec<T[K]> }>;
}

export function record<K, V>(
  keys: TypeSpec<K>,
  values: TypeSpec<V>,
): TypeSpec<Readonly<Record<string, V>>> {
  return new TypeSpec({
    kind: "record",
    keys: keys.toTypeState(),
    values: values.toTypeState(),
  });
}

export function objectType<const T extends SpecMap>(
  fields: T,
): TypeSpec<InferSpecMap<T>> {
  const requiredFields: string[] = [];
  const mapped: Record<string, TypeExpressionState> = {};
  for (const key of Object.keys(fields).sort()) {
    const state = requirePresent(
      fields[key],
      `expression field ${key}`,
    ).toState();
    if (state.default !== undefined) {
      throw new TypeError("object type fields cannot define usage defaults");
    }
    if (state.presence === "required") requiredFields.push(key);
    mapped[key] = state.type;
  }
  return new TypeSpec({
    kind: "object",
    fields: mapped,
    required: requiredFields,
  });
}

export function union<
  const T extends readonly [
    TypeSpec<unknown>,
    TypeSpec<unknown>,
    ...TypeSpec<unknown>[],
  ],
>(...members: T): TypeSpec<InferSpec<T[number]>> {
  return new TypeSpec({
    kind: "union",
    members: members.map((member) => member.toTypeState()),
  });
}

export function primitiveType(
  name: PrimitiveTypeName,
): TypeSpec<string | number | boolean> {
  if (name === "string") return string();
  if (name === "boolean") return boolean();
  return number();
}

export function parameter<const N extends string>(
  value: TypeParameter<N>,
): TypeSpec<unknown> {
  return new TypeSpec<unknown>({
    kind: "parameter",
    parameter: value.toState(),
  });
}

export function ref<
  K extends PropertyDeclarationKind,
  T,
  D extends QueryDomain,
>(target: PropertyRef<K, T, D>): TypeSpec<T>;
export function ref<TFields extends RefFieldMap>(
  target: SchemaRef<TFields>,
): TypeSpec<InferRefFields<TFields>>;
export function ref(
  target:
    | PropertyRef<PropertyDeclarationKind, unknown, QueryDomain>
    | SchemaRef<RefFieldMap>,
): TypeSpec<unknown> {
  const valueTarget: ValueTargetRef = target.ref();
  return new TypeSpec<unknown>({ kind: "reference", target: valueTarget });
}
