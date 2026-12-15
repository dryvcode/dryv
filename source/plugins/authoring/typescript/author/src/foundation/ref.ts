import type {
  ValuePortState,
  DeclarationKind,
  DeclarationRef,
  OperationPortRefState,
  PropertyDeclarationKind,
  QueryDomain,
  SchemaFieldRefState,
  WorkflowPortRefState,
  WorkflowStepRefState,
} from "#/contracts/index";
import type { ValueDeclaration } from "#/foundation/value-declaration";

export class Ref<K extends DeclarationKind, M = unknown> {
  readonly kind: K;
  readonly identity: symbol;
  declare readonly __meta?: M;
  declare private readonly __registeredRefBrand: undefined;

  constructor(kind: K, identity: symbol) {
    this.kind = kind;
    this.identity = identity;
  }

  ref(): DeclarationRef<K> {
    return { kind: this.kind, identity: this.identity };
  }
}

export class GroupRef<M = unknown> extends Ref<"group", M> {
  constructor(identity: symbol) {
    super("group", identity);
  }
}

export class QueryRef<
  TFields extends RefFieldMap = RefFieldMap,
  TInput = unknown,
> extends Ref<"query"> {
  declare readonly __fields?: TFields;
  declare readonly __input: TInput;

  constructor(identity: symbol) {
    super("query", identity);
  }
}

export class PropertyRef<
    K extends PropertyDeclarationKind = PropertyDeclarationKind,
    T = unknown,
    D extends QueryDomain = QueryDomain,
  >
  extends Ref<K, { readonly value: T; readonly queryDomain: D }>
  implements ValueDeclaration<T, D>
{
  declare readonly __value?: T;
  declare readonly __queryDomain?: D;

  constructor(kind: K, identity: symbol) {
    super(kind, identity);
  }
}

export interface RefFieldMeta {
  readonly queryDomain: QueryDomain;
  readonly optional: boolean;
  readonly nullable: boolean;
  readonly array: boolean;
  readonly mutation:
    | "mutable"
    | "create-only"
    | "system"
    | "context"
    | "transition";
  readonly query: boolean;
  readonly sensitive: boolean;
  readonly related: boolean;
}

export type RefFieldLike = {
  readonly __value?: unknown;
  readonly __fieldMeta?: RefFieldMeta;
};
export type RefFieldMap = Readonly<Record<string, RefFieldLike>>;
export type InferRefField<T> = T extends { readonly __value?: infer V }
  ? V
  : never;
export type InferRefFields<T extends RefFieldMap> = {
  readonly [K in keyof T]: InferRefField<T[K]>;
};
export type InferRefFieldMeta<T> = T extends {
  readonly __fieldMeta?: infer M extends RefFieldMeta;
}
  ? M
  : never;

export class SchemaFieldRef<T = unknown> {
  declare readonly __value?: T;
  readonly #schema: DeclarationRef<"schema">;
  readonly #field: string;

  constructor(schema: DeclarationRef<"schema">, field: string) {
    if (!field.trim()) throw new TypeError("schema field must not be empty");
    this.#schema = schema;
    this.#field = field;
  }

  toState(): SchemaFieldRefState {
    return { schema: this.#schema, field: this.#field };
  }
}

export class SchemaRef<TFields extends RefFieldMap = RefFieldMap>
  extends Ref<"schema", { readonly fields: TFields }>
  implements ValueDeclaration<InferRefFields<TFields>, "complex">
{
  declare readonly __fields?: TFields;
  declare readonly __value?: InferRefFields<TFields>;
  declare readonly __queryDomain?: "complex";

  constructor(identity: symbol) {
    super("schema", identity);
  }

  get fields(): {
    readonly [K in Extract<keyof TFields, string>]: SchemaFieldRef<
      InferRefField<TFields[K]>
    >;
  } {
    return new Proxy(
      {},
      {
        get: (_target, name: string | symbol) =>
          typeof name === "string"
            ? new SchemaFieldRef(this.ref(), name)
            : undefined,
      },
    ) as {
      readonly [K in Extract<keyof TFields, string>]: SchemaFieldRef<
        InferRefField<TFields[K]>
      >;
    };
  }

  field<K extends Extract<keyof TFields, string>>(
    name: K,
  ): SchemaFieldRef<InferRefField<TFields[K]>> {
    return new SchemaFieldRef(this.ref(), name);
  }
}

export type ValueRef = PropertyRef | SchemaRef;
/** A value port with an optional canonical name (decision 0012). */
export class NamedPort<V extends ValueRef = ValueRef> {
  readonly name: string;
  readonly value: V;

  constructor(name: string, value: V) {
    if (!name.trim()) throw new TypeError("port name must not be empty");
    this.name = name;
    this.value = value;
  }

  ref(): ReturnType<V["ref"]> {
    return this.value.ref() as ReturnType<V["ref"]>;
  }
}

/** Name a workflow port: `.inputs(port("user", schemas.User))`. */
export function port<V extends ValueRef>(name: string, value: V): NamedPort<V> {
  return new NamedPort(name, value);
}

export type PortInput = ValueRef | NamedPort;
export type ValueRefTuple = readonly PortInput[];

export function valuePortState(value: PortInput): ValuePortState {
  return value instanceof NamedPort
    ? { name: value.name, value: value.value.ref() }
    : { value: value.ref() };
}

export type InferValueRef<T> =
  T extends NamedPort<infer V>
    ? InferValueRef<V>
    : T extends PropertyRef<PropertyDeclarationKind, infer V, QueryDomain>
      ? V
      : T extends SchemaRef<infer F>
        ? InferRefFields<F>
        : never;

export type TupleIndex<T extends readonly unknown[]> =
  Exclude<keyof T, keyof (readonly unknown[])> extends infer K
    ? K extends `${infer N extends number}`
      ? N
      : never
    : never;

export class ExpressionRef<T = unknown> extends Ref<
  "expression",
  { readonly value: T }
> {
  declare readonly __value?: T;
  constructor(identity: symbol) {
    super("expression", identity);
  }
}

export class PolicyRef extends Ref<"policy"> {
  constructor(identity: symbol) {
    super("policy", identity);
  }
}

export class FailureRef<TPayload = unknown> extends Ref<
  "failure",
  { readonly payload: TPayload }
> {
  declare readonly __payload?: TPayload;
  constructor(identity: symbol) {
    super("failure", identity);
  }
}

export class EventRef<TPayload = unknown> extends Ref<
  "event",
  { readonly payload: TPayload }
> {
  declare readonly __payload?: TPayload;
  constructor(identity: symbol) {
    super("event", identity);
  }
}

/** The value behind a nested field, when the schema type is known to the author. */
type NestedValue<T, K extends string> = T extends readonly (infer Item)[]
  ? K extends keyof Item
    ? readonly Item[K][]
    : unknown
  : K extends keyof T
    ? T[K]
    : unknown;

export class OperationPortRef<
  T = unknown,
  D extends "input" | "output" = "input" | "output",
> {
  declare readonly __value?: T;
  readonly #operation: DeclarationRef<"operation">;
  readonly #direction: D;
  readonly #field: string | undefined;
  readonly #path: readonly string[];

  /** `field`: an input field's name; omitted for the output or a whole schema input. */
  constructor(
    operation: DeclarationRef<"operation">,
    direction: D,
    field?: string,
    path: readonly string[] = [],
  ) {
    this.#operation = operation;
    this.#direction = direction;
    this.#field = field;
    this.#path = path;
  }

  /** A nested schema field below this value; through a list, that field of every item. */
  at<K extends string>(name: K): OperationPortRef<NestedValue<T, K>, D> {
    return new OperationPortRef(this.#operation, this.#direction, this.#field, [
      ...this.#path,
      name,
    ]);
  }

  /** The input field's name, if this refers to one. */
  get field(): string | undefined {
    return this.#field;
  }

  toState(): OperationPortRefState {
    return {
      operation: this.#operation,
      direction: this.#direction,
      ...(this.#field === undefined ? {} : { field: this.#field }),
      ...(this.#path.length === 0 ? {} : { path: [...this.#path] }),
    };
  }
}

/** Named input fields: `.input({ userId: properties.Id, changes: schemas.UpdateUser })`. */
export type InputFieldMap = { readonly [name: string]: ValueRef };
/** An operation's single input: named fields, or one schema whose fields are the input. */
export type OperationInputSpec = InputFieldMap | SchemaRef;

/** `Op.in`: the whole input for a schema input, or one ref per named field. */
export type OperationInputRefs<T> = [T] extends [undefined]
  ? never
  : T extends SchemaRef
    ? OperationPortRef<InferValueRef<T>, "input">
    : T extends InputFieldMap
      ? {
          readonly [K in Extract<keyof T, string>]: OperationPortRef<
            InferValueRef<T[K]>,
            "input"
          >;
        }
      : never;

export interface ArrayOperationOutput<V extends ValueRef = ValueRef> {
  readonly array: V;
}

export type OperationOutputSpec = ValueRef | ArrayOperationOutput;

export type OperationOutputRef<T> = [T] extends [undefined]
  ? never
  : OperationPortRef<
      T extends ArrayOperationOutput<infer V>
        ? readonly InferValueRef<V>[]
        : InferValueRef<T>,
      "output"
    >;

/**
 * `Op.in` at runtime: the whole-input ref, whose properties are field refs. Types decide
 * which form an operation allows; the engine validates the IR either way.
 */
export function operationInputRefs(
  operation: DeclarationRef<"operation">,
): unknown {
  const whole = new OperationPortRef(operation, "input");
  return new Proxy(whole, {
    get(target, property) {
      if (typeof property !== "string" || property in target) {
        // Private fields only resolve on the real object, not the proxy.
        const value = Reflect.get(target, property, target) as unknown;
        return typeof value === "function"
          ? (value as () => unknown).bind(target)
          : value;
      }
      return new OperationPortRef(operation, "input", property);
    },
  });
}

export class OperationRef<
  TInput extends OperationInputSpec | undefined =
    | OperationInputSpec
    | undefined,
  TOutput extends OperationOutputSpec | undefined =
    | OperationOutputSpec
    | undefined,
> extends Ref<
  "operation",
  { readonly input: TInput; readonly output: TOutput }
> {
  declare readonly __input?: TInput;
  declare readonly __output?: TOutput;

  constructor(identity: symbol) {
    super("operation", identity);
  }

  get in(): OperationInputRefs<TInput> {
    return operationInputRefs(this.ref()) as OperationInputRefs<TInput>;
  }

  get out(): OperationOutputRef<TOutput> {
    return new OperationPortRef(
      this.ref(),
      "output",
    ) as OperationOutputRef<TOutput>;
  }
}

export class ViewRef<TParts = unknown> extends Ref<
  "view",
  { readonly parts: TParts }
> {
  declare readonly __parts?: TParts;
  constructor(identity: symbol) {
    super("view", identity);
  }
}

export class WorkflowPortRef<
  T = unknown,
  D extends "input" | "output" = "input" | "output",
> {
  declare readonly __value?: T;
  readonly #workflow: DeclarationRef<"workflow">;
  readonly #direction: D;
  readonly #index: number;

  constructor(
    workflow: DeclarationRef<"workflow">,
    direction: D,
    index: number,
  ) {
    this.#workflow = workflow;
    this.#direction = direction;
    this.#index = index;
  }

  toState(): WorkflowPortRefState {
    return {
      workflow: this.#workflow,
      direction: this.#direction,
      index: this.#index,
    };
  }
}

export class WorkflowStepRef<K extends string = string> {
  readonly #workflow: DeclarationRef<"workflow">;
  readonly #step: K;

  constructor(workflow: DeclarationRef<"workflow">, step: K) {
    this.#workflow = workflow;
    this.#step = step;
  }

  toState(): WorkflowStepRefState {
    return { workflow: this.#workflow, step: this.#step };
  }
}

export class WorkflowRef<
  TSteps = unknown,
  TInputs extends ValueRefTuple = ValueRefTuple,
  TOutputs extends ValueRefTuple = ValueRefTuple,
> extends Ref<
  "workflow",
  {
    readonly steps: TSteps;
    readonly inputs: TInputs;
    readonly outputs: TOutputs;
  }
> {
  declare readonly __steps?: TSteps;
  declare readonly __inputs?: TInputs;
  declare readonly __outputs?: TOutputs;

  constructor(identity: symbol) {
    super("workflow", identity);
  }

  input<I extends TupleIndex<TInputs>>(
    index: I,
  ): WorkflowPortRef<InferValueRef<TInputs[I]>, "input"> {
    return new WorkflowPortRef(this.ref(), "input", index);
  }

  output<I extends TupleIndex<TOutputs>>(
    index: I,
  ): WorkflowPortRef<InferValueRef<TOutputs[I]>, "output"> {
    return new WorkflowPortRef(this.ref(), "output", index);
  }

  step<K extends Extract<keyof TSteps, string>>(name: K): WorkflowStepRef<K> {
    return new WorkflowStepRef(this.ref(), name);
  }
}

export class SurfaceRef extends Ref<"surface"> {
  constructor(identity: symbol) {
    super("surface", identity);
  }
}
export class ThemeRef extends Ref<"theme"> {
  constructor(identity: symbol) {
    super("theme", identity);
  }
}
export class FeatureRef extends Ref<"feature"> {
  constructor(identity: symbol) {
    super("feature", identity);
  }
}
export class ApplicationRef extends Ref<"application"> {
  constructor(identity: symbol) {
    super("application", identity);
  }
}

export type RefOf<D> = D extends {
  readonly kind: "schema";
  readonly __fields?: infer TFields extends RefFieldMap;
}
  ? SchemaRef<TFields>
  : D extends {
        readonly kind: "query";
        readonly __fields?: infer TFields extends RefFieldMap;
        readonly __input: infer TInput;
      }
    ? QueryRef<TFields, TInput>
    : D extends { readonly kind: "expression"; readonly __value?: infer V }
      ? ExpressionRef<V>
      : D extends {
            readonly kind: infer K extends PropertyDeclarationKind;
            readonly __value?: infer V;
            readonly __queryDomain?: infer Q extends QueryDomain;
          }
        ? PropertyRef<K, V, Q>
        : D extends { readonly kind: "policy" }
          ? PolicyRef
          : D extends { readonly kind: "failure"; readonly __payload?: infer P }
            ? FailureRef<P>
            : D extends { readonly kind: "event"; readonly __payload?: infer P }
              ? EventRef<P>
              : D extends {
                    readonly kind: "operation";
                    readonly __input?: infer I extends
                      | OperationInputSpec
                      | undefined;
                    readonly __output?: infer O extends
                      | OperationOutputSpec
                      | undefined;
                  }
                ? OperationRef<I, O>
                : D extends {
                      readonly kind: "view";
                      readonly __parts?: infer P;
                    }
                  ? ViewRef<P>
                  : D extends {
                        readonly kind: "workflow";
                        readonly __steps?: infer S;
                        readonly __inputs?: infer I extends ValueRefTuple;
                        readonly __outputs?: infer O extends ValueRefTuple;
                      }
                    ? WorkflowRef<S, I, O>
                    : D extends { readonly kind: "surface" }
                      ? SurfaceRef
                      : D extends { readonly kind: "theme" }
                        ? ThemeRef
                        : D extends { readonly kind: "feature" }
                          ? FeatureRef
                          : D extends { readonly kind: "application" }
                            ? ApplicationRef
                            : D extends { readonly kind: "group" }
                              ? GroupRef
                              : never;

export type RefMap<
  T extends Readonly<Record<string, { readonly kind: DeclarationKind }>>,
> = {
  readonly [K in keyof T]: RefOf<T[K]>;
};

export function createRef<
  D extends { readonly kind: DeclarationKind; readonly identity: symbol },
>(declaration: D): RefOf<D> {
  const { identity } = declaration;
  let value: Ref<DeclarationKind>;
  switch (declaration.kind) {
    case "group":
      value = new GroupRef(identity);
      break;
    case "primitive":
    case "enum":
    case "composite":
    case "literal":
    case "union":
    case "record":
    case "tuple":
    case "generic":
    case "temporal":
      value = new PropertyRef(declaration.kind, identity);
      break;
    case "schema":
      value = new SchemaRef(identity);
      break;
    case "query":
      value = new QueryRef(identity);
      break;
    case "expression":
      value = new ExpressionRef(identity);
      break;
    case "policy":
      value = new PolicyRef(identity);
      break;
    case "failure":
      value = new FailureRef(identity);
      break;
    case "event":
      value = new EventRef(identity);
      break;
    case "operation":
      value = new OperationRef(identity);
      break;
    case "view":
      value = new ViewRef(identity);
      break;
    case "workflow":
      value = new WorkflowRef(identity);
      break;
    case "surface":
      value = new SurfaceRef(identity);
      break;
    case "theme":
      value = new ThemeRef(identity);
      break;
    case "feature":
      value = new FeatureRef(identity);
      break;
    case "application":
      value = new ApplicationRef(identity);
      break;
  }
  return value as RefOf<D>;
}
