import type {
  EnumMemberState,
  EnumPropertyState,
  QueryDomain,
} from "#/contracts/index";
import { requirePresent, requireText } from "#/foundation/metadata";
import { PropertyDeclarationBase } from "#/definitions/properties/base";

type OrderedEnumDeclaration<T extends string | number | boolean> =
  | EnumPropertyDeclaration<T, "temporal">
  | EnumPropertyDeclaration<T, "scalar">;

export class EnumPropertyDeclaration<
  T extends string | number | boolean,
  D extends Extract<QueryDomain, "scalar" | "temporal"> = "scalar",
> extends PropertyDeclarationBase<"enum", T, D> {
  readonly #values: Record<string, EnumMemberState>;
  private _ordered = false;

  constructor(values: Readonly<Record<string, EnumMemberState>>) {
    super("enum");
    if (Object.keys(values).length === 0) {
      throw new TypeError("enum values must not be empty");
    }
    for (const key of Object.keys(values)) {
      requireMemberKey(key);
    }
    this.#values = { ...values };
  }

  ordered(): EnumPropertyDeclaration<T, "temporal">;
  ordered(value: true): EnumPropertyDeclaration<T, "temporal">;
  ordered(value: false): EnumPropertyDeclaration<T, "scalar">;
  ordered(value = true): OrderedEnumDeclaration<T> {
    this._ordered = value;
    return this as unknown as OrderedEnumDeclaration<T>;
  }

  override toState(): EnumPropertyState {
    return {
      identity: this.identity,
      kind: "enum",
      values: { ...this.#values },
      ordered: this._ordered,
      ...this.propertyMetadataState(),
    };
  }
}

export function enumMember(
  value: string | number | boolean,
  options: { readonly title?: string; readonly description?: string } = {},
): EnumMemberState {
  return {
    value,
    ...(options.title === undefined
      ? {}
      : { title: requireText(options.title, "enum member title") }),
    ...(options.description === undefined
      ? {}
      : {
          description: requireText(
            options.description,
            "enum member description",
          ),
        }),
  };
}

type EnumScalar = EnumMemberState["value"];
type EnumInput = EnumScalar | EnumMemberState;
type EnumValue<T> = T extends EnumMemberState ? T["value"] : T;

function requireMemberKey(key: string): void {
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) {
    throw new TypeError(
      `invalid enum member key ${JSON.stringify(key)}: expected an identifier`,
    );
  }
}

export function enumeration<const T extends readonly string[]>(
  values: T,
): EnumPropertyDeclaration<T[number]>;
export function enumeration<
  const T extends Readonly<Record<string, EnumInput>>,
>(values: T): EnumPropertyDeclaration<EnumValue<T[keyof T]>>;
export function enumeration(
  values: readonly string[] | Readonly<Record<string, EnumInput>>,
): EnumPropertyDeclaration<EnumScalar> {
  const members = new Map<string, EnumMemberState>();
  if (Array.isArray(values)) {
    for (const value of values as readonly unknown[]) {
      if (typeof value !== "string") {
        throw new TypeError("enum list members must be strings");
      }
      const key = value.replace(/([A-Za-z0-9])-(?=[A-Za-z0-9])/g, "$1_");
      requireMemberKey(key);
      if (members.has(key)) {
        throw new TypeError(`duplicate enum member key ${JSON.stringify(key)}`);
      }
      members.set(key, { value });
    }
  } else {
    const entries: [string, EnumInput][] = Object.entries(values);
    for (const [key, value] of entries) {
      const member = requirePresent(value, `enum member ${key}`);
      members.set(
        key,
        typeof member === "object" ? { ...member } : { value: member },
      );
    }
  }
  const sortedKeys = [...members.keys()].sort();
  return new EnumPropertyDeclaration(
    Object.fromEntries(
      sortedKeys.map((key) => [key, requirePresent(members.get(key), key)]),
    ),
  );
}
