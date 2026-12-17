import type {
  QueryColumnState,
  QueryComparisonOperator,
  QueryOrderState,
  QueryPredicateState,
  QueryRelationState,
  QuerySelectionState,
  ReadQueryState,
} from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import { optionalOrigin, optionalOwner } from "#/foundation/metadata";
import type {
  ExpressionRef,
  ValueRef,
  InferValueRef,
  InferRefField,
  InferRefFields,
  PropertyRef,
  RefFieldMap,
  SchemaFieldRef,
  SchemaRef,
} from "#/foundation/ref";

class QueryArgument<T> {
  declare readonly __value: T;

  constructor(readonly name: string) {}
}

/** True when every condition is true; conditions nest without limit. */
export function allOf(
  ...items: readonly QueryPredicateState[]
): QueryPredicateState {
  return { kind: "all", items };
}

/** True when at least one condition is true. */
export function anyOf(
  ...items: readonly QueryPredicateState[]
): QueryPredicateState {
  return { kind: "any", items };
}

/** True when the condition is false. */
export function not(item: QueryPredicateState): QueryPredicateState {
  return { kind: "not", item };
}

export class QuerySelection<T = unknown> {
  declare readonly __value?: T;

  constructor(readonly state: QuerySelectionState) {}
}

export class QueryColumn<T> extends QuerySelection<T> {
  constructor(readonly column: QueryColumnState) {
    super({ kind: "field", column });
  }

  compare(
    operator: QueryComparisonOperator,
    parameter: QueryArgument<NonNullable<T>>,
  ): QueryPredicateState {
    return {
      kind: "comparison",
      column: this.column,
      operator,
      parameter: parameter.name,
    };
  }

  notEqual(parameter: QueryArgument<NonNullable<T>>): QueryPredicateState {
    return this.compare("not-equal", parameter);
  }

  contains(
    parameter: QueryArgument<NonNullable<T> & string>,
  ): QueryPredicateState {
    return this.compare("contains", parameter);
  }

  starts(
    parameter: QueryArgument<NonNullable<T> & string>,
  ): QueryPredicateState {
    return this.compare("starts-with", parameter);
  }

  ends(parameter: QueryArgument<NonNullable<T> & string>): QueryPredicateState {
    return this.compare("ends-with", parameter);
  }

  /** The column is one of the values of a list parameter. */
  in(
    parameter: QueryArgument<NonNullable<T>> | QueryArgument<NonNullable<T>[]>,
  ): QueryPredicateState {
    return this.compare("in", parameter as QueryArgument<NonNullable<T>>);
  }

  /** The column is none of the values of a list parameter. */
  notIn(
    parameter: QueryArgument<NonNullable<T>> | QueryArgument<NonNullable<T>[]>,
  ): QueryPredicateState {
    return this.compare("not-in", parameter as QueryArgument<NonNullable<T>>);
  }

  eq(parameter: QueryArgument<NonNullable<T>>): QueryPredicateState {
    return this.compare("equal", parameter);
  }

  /** Compare with a fixed value instead of a parameter, so no caller can change it. */
  eqValue(
    value: NonNullable<T> & (string | number | boolean),
  ): QueryPredicateState {
    return {
      kind: "comparison",
      column: this.column,
      operator: "equal",
      constant: value,
    };
  }

  isNull(isNull = true): QueryPredicateState {
    return { kind: "null", column: this.column, isNull };
  }

  order(direction: QueryOrderState["direction"]): QueryOrderState {
    return { column: this.column, direction };
  }
}

type Selection = Readonly<Record<string, QuerySelection>>;
type QueryFields<F extends RefFieldMap> = {
  readonly [K in keyof F]: QueryColumn<InferRefField<F[K]>>;
};

function selectionState(select: Selection): ReadQueryState["select"] {
  return Object.fromEntries(
    Object.entries(select).map(([name, item]) => [name, item.state]),
  );
}

export class QueryRow<F extends RefFieldMap> {
  readonly fields: QueryFields<F>;

  constructor(
    readonly schema: SchemaRef<F>,
    readonly path: readonly QueryRelationState[] = [],
  ) {
    this.fields = new Proxy(
      {},
      {
        get: (_, key: string | symbol) => {
          if (typeof key !== "string") return undefined;
          return new QueryColumn({
            path,
            field: { schema: schema.ref(), field: key },
          });
        },
      },
    ) as QueryFields<F>;
  }

  /** Rank matches on the root row, with the most relevant first. */
  relevance(): "relevance" {
    if (this.path.length)
      throw new TypeError("Relevance belongs to the root row");
    return "relevance";
  }

  compute<V extends ValueRef>(
    rule: ExpressionRef,
    value: V,
  ): QuerySelection<InferValueRef<V>> {
    if (this.path.length)
      throw new TypeError(
        "Compute inside a related selection's local row callback",
      );
    return new QuerySelection({
      kind: "expression",
      rule: rule.ref(),
      value: value.ref(),
    });
  }
  follow<T extends RefFieldMap>(
    field: SchemaFieldRef,
    target: SchemaRef<T>,
  ): QueryRow<T> {
    return new QueryRow(target, [
      ...this.path,
      { field: field.toState(), direction: "forward" },
    ]);
  }

  reverse<T extends RefFieldMap>(
    field: SchemaFieldRef,
    owner: SchemaRef<T>,
  ): QueryRow<T> {
    return new QueryRow(owner, [
      ...this.path,
      { field: field.toState(), direction: "reverse" },
    ]);
  }

  select<const S extends Selection>(
    select: (row: QueryRow<F>) => S,
    order?: (row: QueryRow<F>) => readonly QueryOrderState[],
  ): QuerySelection<InferRefFields<S> | readonly InferRefFields<S>[] | null> {
    const row = new QueryRow(this.schema);
    return new QuerySelection({
      kind: "related",
      path: this.path,
      select: selectionState(select(row)),
      order: order?.(row) ?? [],
    });
  }

  count(
    value: PropertyRef<"primitive", number>,
    where?: (row: QueryRow<F>) => readonly QueryPredicateState[],
  ): QuerySelection<number> {
    const row = new QueryRow(this.schema);
    return new QuerySelection({
      kind: "count",
      path: this.path,
      value: value.ref(),
      where: where?.(row) ?? [],
    });
  }

  private aggregate<T>(
    fn: AggregateFunction,
    field: QueryColumn<unknown>,
    value: PropertyRef,
    where?: Where<F>,
  ): QuerySelection<T | null> {
    return new QuerySelection({
      kind: "aggregate",
      function: fn,
      path: this.path,
      field: field.column.field,
      value: value.ref(),
      where: where?.(new QueryRow(this.schema)) ?? [],
    });
  }

  /** The sum of a number field over the related records; empty when none match. */
  sum(
    field: QueryColumn<number | null | undefined>,
    value: PropertyRef<"primitive", number>,
    where?: Where<F>,
  ): QuerySelection<number | null> {
    return this.aggregate("sum", field, value, where);
  }

  /** The average of a number field over the related records; empty when none match. */
  average(
    field: QueryColumn<number | null | undefined>,
    value: PropertyRef<"primitive", number>,
    where?: Where<F>,
  ): QuerySelection<number | null> {
    return this.aggregate("average", field, value, where);
  }

  /** The smallest value of a field; `value` is the field's own property. */
  min<T>(
    field: QueryColumn<T>,
    value: PropertyRef,
    where?: Where<F>,
  ): QuerySelection<NonNullable<T> | null> {
    return this.aggregate("min", field, value, where);
  }

  /** The largest value of a field; `value` is the field's own property. */
  max<T>(
    field: QueryColumn<T>,
    value: PropertyRef,
    where?: Where<F>,
  ): QuerySelection<NonNullable<T> | null> {
    return this.aggregate("max", field, value, where);
  }

  /** Whether any related record matches. */
  exists(
    value: PropertyRef<"primitive", boolean>,
    where?: Where<F>,
  ): QuerySelection<boolean> {
    return new QuerySelection({
      kind: "exists",
      path: this.path,
      value: value.ref(),
      where: where?.(new QueryRow(this.schema)) ?? [],
    });
  }
}

type Where<F extends RefFieldMap> = (
  row: QueryRow<F>,
) => readonly QueryPredicateState[];

type AggregateFunction = Extract<
  QuerySelectionState,
  { readonly kind: "aggregate" }
>["function"];

type TextColumn = QueryColumn<string | null | undefined>;
type FullTextOptions = {
  readonly parameter: QueryArgument<string>;
  readonly fields: readonly [TextColumn, ...TextColumn[]];
  readonly facets?: Readonly<Record<string, QueryColumn<unknown>>>;
} & (
  | { readonly sort?: never; readonly orders?: never }
  | {
      readonly sort: QueryArgument<string>;
      readonly orders: Readonly<Record<string, QueryOrderState | "relevance">>;
    }
);

type Parameter =
  | PropertyRef
  | {
      readonly value: PropertyRef;
      readonly optional: true;
      /** What an unsent value does; omission means no filtering. */
      readonly absent?: "skip" | "empty" | "require";
      /** A list of the property, for `in` and `not-in`. */
      readonly array?: true;
    };
type Parameters = Readonly<Record<string, Parameter>>;
type EmptyQueryShape = Readonly<Record<never, never>>;

type ExtraArguments<P> = P extends { readonly __extra?: infer X }
  ? unknown extends X
    ? EmptyQueryShape
    : {
        readonly [K in keyof X]: QueryArgument<
          X[K] extends { readonly value: infer V }
            ? InferRefField<V>
            : InferRefField<X[K]>
        >;
      }
  : EmptyQueryShape;
type Arguments<P> =
  P extends SchemaRef<infer Fields>
    ? {
        readonly [K in keyof Fields]: QueryArgument<
          NonNullable<InferRefField<Fields[K]>>
        >;
      } & ExtraArguments<P>
    : {
        readonly [K in keyof P]: QueryArgument<
          P[K] extends { readonly value: infer V }
            ? InferRefField<V>
            : InferRefField<P[K]>
        >;
      };

function parametersState(values: Parameters): ReadQueryState["parameters"] {
  return Object.fromEntries(
    Object.entries(values).map(([name, parameter]) => [
      name,
      "optional" in parameter
        ? {
            value: parameter.value.ref(),
            optional: true,
            ...(parameter.absent === undefined
              ? {}
              : { absent: parameter.absent }),
            ...(parameter.array === undefined ? {} : { array: true as const }),
          }
        : { value: parameter.ref(), optional: false },
    ]),
  );
}

export class QueryDeclaration<
  F extends RefFieldMap,
  P = EmptyQueryShape,
  S extends Selection = EmptyQueryShape,
> extends Declaration<"query"> {
  declare readonly __fields?: S;
  declare readonly __input: P extends SchemaRef ? P : unknown;
  #inputSchema: SchemaRef | undefined;
  readonly #row: QueryRow<F>;
  #parameters: ReadQueryState["parameters"] = {};
  #arguments: unknown = {};
  #where: ReadQueryState["where"] = [];
  #rules: NonNullable<ReadQueryState["rules"]> = [];
  rules(...values: readonly ExpressionRef<boolean>[]): this {
    this.#rules = values.map((value) => value.ref());
    return this;
  }
  #select: ReadQueryState["select"] = {};
  #order: ReadQueryState["order"] = [];
  #cardinality: ReadQueryState["cardinality"] = "many";
  #includeDeleted = false;
  #page?: ReadQueryState["page"];
  #keyset?: ReadQueryState["keyset"];
  #pages?: ReadQueryState["pages"];
  #most?: number;
  #dynamic?: ReadQueryState["dynamic"];
  #fullText?: ReadQueryState["fullText"];

  constructor(root: SchemaRef<F>) {
    super("query");
    this.#row = new QueryRow(root);
  }

  params<const Next extends Parameters>(
    values: Next,
  ): QueryDeclaration<F, Next, S> {
    if (this.#inputSchema !== undefined) {
      throw new TypeError(
        "params(...) after input(schema) would drop the input schema; pass the extra parameters as input(schema, extra)",
      );
    }
    this.#parameters = parametersState(values);
    this.#arguments = Object.fromEntries(
      Object.keys(values).map((name) => [name, new QueryArgument(name)]),
    );
    return this as unknown as QueryDeclaration<F, Next, S>;
  }

  /**
   * Take the parameters from the fields of `schema`. `extra` adds parameters that are not fields of it (for
   * example a cursor); they are bound on the operation like any other parameter.
   */
  input<
    const Input extends SchemaRef,
    const Extra extends Parameters = EmptyQueryShape,
  >(
    schema: Input,
    extra?: Extra,
  ): QueryDeclaration<F, Input & { readonly __extra?: Extra }, S> {
    if (
      Object.keys(this.#parameters).length > 0 &&
      this.#inputSchema === undefined
    ) {
      throw new TypeError(
        "input(schema) after params(...) would drop the parameters; pass them as input(schema, extra)",
      );
    }
    this.#inputSchema = schema;
    this.#parameters = parametersState(extra ?? {});
    this.#arguments = new Proxy(
      {},
      {
        get: (_target, name: string | symbol) =>
          typeof name === "string" ? new QueryArgument(name) : undefined,
      },
    );
    return this as unknown as QueryDeclaration<
      F,
      Input & { readonly __extra?: Extra },
      S
    >;
  }

  where(
    configure: (
      row: QueryRow<F>,
      args: Arguments<P>,
    ) => readonly QueryPredicateState[],
  ): this {
    this.#where = configure(this.#row, this.#arguments as Arguments<P>);
    return this;
  }

  select<const Next extends Selection>(
    configure: (row: QueryRow<F>, args: Arguments<P>) => Next,
  ): QueryDeclaration<F, P, Next> {
    this.#select = selectionState(
      configure(this.#row, this.#arguments as Arguments<P>),
    );
    return this as unknown as QueryDeclaration<F, P, Next>;
  }

  orderBy(configure: (row: QueryRow<F>) => readonly QueryOrderState[]): this {
    this.#order = configure(this.#row);
    return this;
  }

  /** Search root fields and count matching facet values before keyset paging. */
  fullText(
    configure: (row: QueryRow<F>, args: Arguments<P>) => FullTextOptions,
  ): this {
    if (this.#fullText)
      throw new TypeError("A read can only declare fullText once");
    const { parameter, fields, facets, sort, orders } = configure(
      this.#row,
      this.#arguments as Arguments<P>,
    );
    const rootField = ({ column }: QueryColumn<unknown> | QueryOrderState) => {
      if (
        column.path.length ||
        column.field.schema.identity !== this.#row.schema.identity
      )
        throw new TypeError("Search requires fields from the root row");
      return column.field;
    };
    for (const choice of Object.values(orders ?? {})) {
      if (choice !== "relevance") rootField(choice);
    }
    this.#fullText = {
      parameter: parameter.name,
      fields: fields.map(rootField),
      facets: Object.fromEntries(
        Object.entries(facets ?? {}).map(([name, item]) => [
          name,
          rootField(item),
        ]),
      ),
      ...(sort === undefined ? {} : { sort: sort.name }),
      orders: orders ?? {},
    };
    return this;
  }

  page(
    configure: (args: Arguments<P>) => {
      readonly limit: QueryArgument<number>;
      readonly offset: QueryArgument<number>;
      readonly maxLimit: number;
      readonly defaultLimit?: number;
    },
  ): this {
    const { limit, offset, maxLimit, defaultLimit } = configure(
      this.#arguments as Arguments<P>,
    );
    this.#page = {
      limit: limit.name,
      offset: offset.name,
      maxLimit,
      ...(defaultLimit === undefined ? {} : { defaultLimit }),
    };
    return this;
  }

  /** Page by page number, counted from 1; a missing page is the first. */
  pages(
    configure: (args: Arguments<P>) => {
      readonly page: QueryArgument<number>;
      readonly size: QueryArgument<number>;
      readonly maxSize: number;
      readonly defaultSize?: number;
    },
  ): this {
    const { page, size, maxSize, defaultSize } = configure(
      this.#arguments as Arguments<P>,
    );
    this.#pages = {
      page: page.name,
      size: size.name,
      maxSize,
      ...(defaultSize === undefined ? {} : { defaultSize }),
    };
    return this;
  }

  /**
   * Let the caller sort (`field` or `-field`), search and select at request
   * time, each from the listed fields of the root row.
   */
  dynamic(
    configure: (
      row: QueryRow<F>,
      args: Arguments<P>,
    ) => {
      readonly sort?: {
        readonly parameter: QueryArgument<string>;
        readonly fields: readonly QueryColumn<unknown>[];
      };
      readonly search?: {
        readonly parameter: QueryArgument<string>;
        readonly fields: readonly QueryColumn<unknown>[];
      };
      readonly select?: {
        readonly parameter: QueryArgument<string> | QueryArgument<string[]>;
        readonly fields: readonly QueryColumn<unknown>[];
      };
    },
  ): this {
    const chosen = configure(this.#row, this.#arguments as Arguments<P>);
    const input = (
      item:
        | {
            readonly parameter: { readonly name: string };
            readonly fields: readonly QueryColumn<unknown>[];
          }
        | undefined,
    ) =>
      item === undefined
        ? {}
        : {
            parameter: item.parameter.name,
            fields: item.fields.map(({ column }) => {
              if (
                column.path.length ||
                column.field.schema.identity !== this.#row.schema.identity
              )
                throw new TypeError(
                  "dynamic requires fields from the root row",
                );
              return column.field;
            }),
          };
    const dynamic = {
      ...(chosen.sort ? { sort: input(chosen.sort) } : {}),
      ...(chosen.search ? { search: input(chosen.search) } : {}),
      ...(chosen.select ? { select: input(chosen.select) } : {}),
    } as NonNullable<ReadQueryState["dynamic"]>;
    if (Object.keys(dynamic).length === 0)
      throw new TypeError("dynamic names at least one of sort, search, select");
    this.#dynamic = dynamic;
    return this;
  }

  /**
   * Page by keyset: rows after an opaque cursor, in the declared order with the
   * primary key breaking ties. `after` is one optional string parameter.
   */
  keyset(
    configure: (args: Arguments<P>) => {
      readonly limit: QueryArgument<number>;
      readonly after: QueryArgument<string>;
      readonly maxLimit: number;
      readonly defaultLimit?: number;
    },
  ): this {
    const { limit, after, maxLimit, defaultLimit } = configure(
      this.#arguments as Arguments<P>,
    );
    this.#keyset = {
      limit: limit.name,
      after: after.name,
      maxLimit,
      ...(defaultLimit === undefined ? {} : { defaultLimit }),
    };
    return this;
  }

  /** The most rows an unpaged read of many rows returns. */
  most(rows: number): this {
    if (!Number.isInteger(rows) || rows <= 0)
      throw new TypeError("most is a positive number of rows");
    this.#most = rows;
    return this;
  }

  /** Also read records marked deleted. */
  includeDeleted(): this {
    this.#includeDeleted = true;
    return this;
  }

  zeroOrOne(): this {
    this.#cardinality = "zero-or-one";
    return this;
  }

  override toState(): ReadQueryState {
    return {
      kind: "query",
      identity: this.identity,
      root: this.#row.schema.ref(),
      parameters: this.#parameters,
      ...(this.#inputSchema ? { inputSchema: this.#inputSchema.ref() } : {}),
      where: this.#where,
      ...(this.#rules.length ? { rules: this.#rules } : {}),
      select: this.#select,
      cardinality: this.#cardinality,
      ...(this.#includeDeleted ? { includeDeleted: true as const } : {}),
      order: this.#order,
      ...(this.#page === undefined ? {} : { page: this.#page }),
      ...(this.#keyset === undefined ? {} : { keyset: this.#keyset }),
      ...(this.#pages === undefined ? {} : { pages: this.#pages }),
      ...(this.#most === undefined ? {} : { most: this.#most }),
      ...(this.#dynamic === undefined ? {} : { dynamic: this.#dynamic }),
      ...(this.#fullText === undefined ? {} : { fullText: this.#fullText }),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
    };
  }
}

export const readQuery = {
  from<F extends RefFieldMap>(root: SchemaRef<F>): QueryDeclaration<F> {
    return new QueryDeclaration(root);
  },
};

export function all(
  ...predicates: readonly QueryPredicateState[]
): readonly QueryPredicateState[] {
  return predicates;
}
