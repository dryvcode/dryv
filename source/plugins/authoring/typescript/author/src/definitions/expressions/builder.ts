import type { CanonicalScalar } from "#/contracts/index";
import {
  context,
  expression,
  type ExpressionDeclaration,
  value,
} from "#/definitions/expressions/expression";

/** A literal, another operand, or null. */
export type OperandInput = Operand | CanonicalScalar | null;

function lift(input: OperandInput): ExpressionDeclaration {
  return input instanceof Operand ? input.expr : value(input);
}

function join(
  operator: "and" | "or",
  items: readonly ExpressionDeclaration[],
): ExpressionDeclaration<boolean> {
  if (items.length === 0) {
    throw new TypeError(`${operator} requires at least one condition`);
  }
  if (items.length === 1) return items[0] as ExpressionDeclaration<boolean>;
  return operator === "and"
    ? expression.and(
        ...(items as [
          ExpressionDeclaration,
          ExpressionDeclaration,
          ...ExpressionDeclaration[],
        ]),
      )
    : expression.or(
        ...(items as [
          ExpressionDeclaration,
          ExpressionDeclaration,
          ...ExpressionDeclaration[],
        ]),
      );
}

/**
 * Readable authoring handle over one expression value (a schema field, a literal or a combination).
 *
 * Every method lowers to the existing closed expression IR (comparison, logical, unary, arithmetic),
 * so no generator needs to learn new node kinds: `isNull`, `in`, `between` and `implies` are
 * authoring conveniences, not new semantics.
 */
export class Operand {
  constructor(readonly expr: ExpressionDeclaration) {}

  eq(other: OperandInput): Operand {
    return new Operand(expression.equal(this.expr, lift(other)));
  }
  ne(other: OperandInput): Operand {
    return new Operand(expression.notEqual(this.expr, lift(other)));
  }
  lt(other: OperandInput): Operand {
    return new Operand(expression.lessThan(this.expr, lift(other)));
  }
  lte(other: OperandInput): Operand {
    return new Operand(expression.lessThanOrEqual(this.expr, lift(other)));
  }
  gt(other: OperandInput): Operand {
    return new Operand(expression.greaterThan(this.expr, lift(other)));
  }
  gte(other: OperandInput): Operand {
    return new Operand(expression.greaterThanOrEqual(this.expr, lift(other)));
  }

  isNull(): Operand {
    return this.eq(null);
  }
  isNotNull(): Operand {
    return this.ne(null);
  }

  /** Membership in a fixed, non-empty list of literals. */
  in(options: readonly OperandInput[]): Operand {
    if (options.length === 0) {
      throw new TypeError("in requires at least one option");
    }
    return new Operand(
      join(
        "or",
        options.map((option) => this.eq(option).expr),
      ),
    );
  }
  notIn(options: readonly OperandInput[]): Operand {
    return this.in(options).not();
  }

  /** Inclusive range check. */
  between(min: OperandInput, max: OperandInput): Operand {
    return new Operand(join("and", [this.gte(min).expr, this.lte(max).expr]));
  }

  add(other: OperandInput): Operand {
    return new Operand(expression.add(this.expr, lift(other)));
  }
  subtract(other: OperandInput): Operand {
    return new Operand(expression.subtract(this.expr, lift(other)));
  }
  multiply(other: OperandInput): Operand {
    return new Operand(expression.multiply(this.expr, lift(other)));
  }
  divide(other: OperandInput): Operand {
    return new Operand(expression.divide(this.expr, lift(other)));
  }

  and(...others: readonly Operand[]): Operand {
    return new Operand(join("and", [this.expr, ...others.map((o) => o.expr)]));
  }
  or(...others: readonly Operand[]): Operand {
    return new Operand(join("or", [this.expr, ...others.map((o) => o.expr)]));
  }
  not(): Operand {
    return new Operand(expression.not(this.expr));
  }
  /** `this` implies `other`: when this holds, other must hold. */
  implies(other: Operand): Operand {
    return this.not().or(other);
  }
}

/** Typed field operands for a schema's effective fields. */
export type FieldOperands<TFields> = {
  readonly [K in Extract<keyof TFields, string>]: Operand;
};

/** Build the field-operand view used inside `schema.check(...)`. */
export function fieldOperands<TFields>(
  contextName: string,
): FieldOperands<TFields> {
  return new Proxy({} as FieldOperands<TFields>, {
    get: (_target, property) =>
      typeof property === "string"
        ? new Operand(context(contextName, property))
        : undefined,
  });
}

function allOf(items: readonly Operand[]): Operand {
  return new Operand(
    join(
      "and",
      items.map((o) => o.expr),
    ),
  );
}
function anyOf(items: readonly Operand[]): Operand {
  return new Operand(
    join(
      "or",
      items.map((o) => o.expr),
    ),
  );
}
function needTwo(name: string, items: readonly Operand[]): void {
  if (items.length < 2) {
    throw new TypeError(`${name} requires at least two fields`);
  }
}

/** Condition helpers that combine operands. */
export const when = Object.freeze({
  all: (...items: readonly Operand[]): Operand => allOf(items),
  any: (...items: readonly Operand[]): Operand => anyOf(items),
  not: (item: Operand): Operand => item.not(),
  /** Either every field is set or none is. */
  allOrNone(...fields: readonly Operand[]): Operand {
    needTwo("allOrNone", fields);
    return anyOf([
      allOf(fields.map((f) => f.isNull())),
      allOf(fields.map((f) => f.isNotNull())),
    ]);
  },
  /** Exactly one of the fields is set. */
  exactlyOne(...fields: readonly Operand[]): Operand {
    needTwo("exactlyOne", fields);
    return anyOf(
      fields.map((_chosen, index) =>
        allOf(
          fields.map((f, position) =>
            position === index ? f.isNotNull() : f.isNull(),
          ),
        ),
      ),
    );
  },
  /** At most one of the fields is set. */
  atMostOne(...fields: readonly Operand[]): Operand {
    needTwo("atMostOne", fields);
    return anyOf([
      allOf(fields.map((f) => f.isNull())),
      when.exactlyOne(...fields),
    ]);
  },
});

/** A rule body: reads the schema's fields and returns the condition that must hold. */
export type RuleBuilder<K extends string = string> = (
  fields: Record<K, Operand>,
) => Operand;

/**
 * Named rule templates for the checks schemas repeat. Use them as the body of `schema.rule(...)`:
 * `.rule("WindowIsOrdered", rule.ordered("validFrom", "validUntil"))`. Each expands to plain
 * conditions, so the compiled contract is explicit and portable.
 */
export const rule = Object.freeze({
  /** When both fields are set, `from` comes before `until` (or equals it with `allowEqual`). */
  ordered<const K extends string>(
    from: K,
    until: K,
    options: { readonly allowEqual?: boolean } = {},
  ): RuleBuilder<K> {
    return (fields) =>
      when.any(
        fields[from].isNull(),
        fields[until].isNull(),
        options.allowEqual
          ? fields[from].lte(fields[until])
          : fields[from].lt(fields[until]),
      );
  },
  /** The two fields never hold the same value (for example a parent that is not itself). */
  differs<const K extends string>(a: K, b: K): RuleBuilder<K> {
    return (fields) => fields[a].ne(fields[b]);
  },
  /** At least one of the fields is set. */
  atLeastOne<const K extends string>(...names: readonly K[]): RuleBuilder<K> {
    return (fields) =>
      when.any(...names.map((name) => fields[name].isNotNull()));
  },
  /** Exactly one of the fields is set. */
  exactlyOne<const K extends string>(...names: readonly K[]): RuleBuilder<K> {
    return (fields) => when.exactlyOne(...names.map((name) => fields[name]));
  },
  /** At most one of the fields is set. */
  atMostOne<const K extends string>(...names: readonly K[]): RuleBuilder<K> {
    return (fields) => when.atMostOne(...names.map((name) => fields[name]));
  },
  /** Either all of the fields are set or none is. */
  allOrNone<const K extends string>(...names: readonly K[]): RuleBuilder<K> {
    return (fields) => when.allOrNone(...names.map((name) => fields[name]));
  },
});
