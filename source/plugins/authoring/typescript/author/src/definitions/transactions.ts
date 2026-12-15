import type { OperationScopeBindingInput } from "#/behavior/operation";
import { scopeBindingStates } from "#/behavior/scope";
import { Declaration } from "#/foundation/declaration";
import { optionalOwner } from "#/foundation/metadata";
import type {
  EventRef,
  ExpressionRef,
  FailureRef,
  InferRefFields,
  InferValueRef,
  OperationInputSpec,
  OperationOutputSpec,
  OperationRef,
  PolicyRef,
  RefFieldMap,
  SchemaRef,
  ValueRef,
} from "#/foundation/ref";
import type {
  CanonicalValue,
  TransactionQueryState,
  TransactionStepState,
  TransactionValueState,
} from "#/contracts/index";
export type TransactionSymbol<T> = TransactionReference<T> & {
  readonly [K in keyof T]-?: TransactionSymbol<T[K]>;
};
const sources = new WeakMap<object, TransactionValueState>();
export class TransactionReference<T> {
  declare readonly __value: T;
  constructor(state: TransactionValueState) {
    sources.set(this, state);
  }
  at(...path: readonly string[]): TransactionSymbol<unknown> {
    const state = sources.get(this);
    if (!state) throw new TypeError("Unknown transaction symbol");
    return symbol({ ...state, path: [...(state.path ?? []), ...path] });
  }
  [Symbol.toPrimitive](): never {
    throw new TypeError(
      "Transaction values are symbolic; use named expressions",
    );
  }
}
function symbol<T>(state: TransactionValueState): TransactionSymbol<T> {
  const result = new Proxy(new TransactionReference<T>(state), {
    get(target, key) {
      if (key in target || typeof key === "symbol")
        return Reflect.get(target, key);
      return symbol({ ...state, path: [...(state.path ?? []), key] });
    },
  }) as TransactionSymbol<T>;
  sources.set(result, state);
  return result;
}
export type TransactionContextValue =
  | CanonicalValue
  | TransactionReference<unknown>
  | { readonly [name: string]: TransactionContextValue };
export type TransactionBinding<T> =
  | TransactionSymbol<T>
  | (T extends readonly (infer V)[]
      ? readonly V[]
      : T extends object
        ? { readonly [K in keyof T]: TransactionBinding<T[K]> }
        : T);
function binding(value: unknown): TransactionValueState {
  if (value instanceof TransactionReference) {
    const state = sources.get(value);
    if (!state) throw new TypeError("Unknown transaction symbol");
    return state;
  }
  if (value !== null && typeof value === "object" && !Array.isArray(value)) {
    const fields: Record<string, TransactionValueState> = {};
    for (const [key, item] of Object.entries(value))
      fields[key] = binding(item);
    return { kind: "object", fields };
  }
  if (
    value === null ||
    typeof value === "string" ||
    typeof value === "boolean" ||
    (typeof value === "number" && Number.isFinite(value)) ||
    Array.isArray(value)
  )
    return { kind: "literal", value: value as CanonicalValue };
  throw new TypeError(
    "Transaction bindings require symbolic values or finite literals",
  );
}
type Input<I> = I extends SchemaRef
  ? InferValueRef<I>
  : I extends Record<string, ValueRef>
    ? { [K in keyof I]: InferValueRef<I[K]> }
    : Record<string, never>;
type Output<O> = O extends ValueRef
  ? InferValueRef<O>
  : O extends { array: infer V extends ValueRef }
    ? InferValueRef<V>[]
    : null;
export type StepFields<F extends RefFieldMap> = {
  readonly [K in keyof InferRefFields<F>]?: TransactionBinding<
    InferRefFields<F>[K]
  >;
};
export interface FindStep<F extends RefFieldMap> {
  where: StepFields<F>;
  missing: FailureRef;
  scope?: readonly OperationScopeBindingInput[];
}
export class TransactionBuilder<I> {
  readonly input: TransactionSymbol<I>;
  readonly declarations: TransactionStepState[] = [];
  private readonly names: Set<string>;
  constructor(
    input: TransactionSymbol<I> = symbol({ kind: "input" }),
    names = new Set<string>(),
  ) {
    this.input = input;
    this.names = names;
  }
  private add(step: TransactionStepState): void {
    if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(step.name) || this.names.has(step.name))
      throw new TypeError("Transaction step names must be unique identifiers");
    this.names.add(step.name);
    this.declarations.push(step);
  }
  call<
    A extends OperationInputSpec | undefined,
    B extends OperationOutputSpec | undefined,
  >(
    name: string,
    operation: OperationRef<A, B>,
    input: TransactionBinding<Input<A>>,
  ): TransactionSymbol<Output<B>> {
    this.add({
      kind: "call",
      name,
      operation: operation.ref(),
      input: binding(input),
    });
    return symbol({ kind: "step", step: name });
  }
  /** A value the caller's policy provides, never taken from the request. */
  policy<T = string>(policy: PolicyRef, name: string): TransactionSymbol<T> {
    return symbol({ kind: "policy", policy: policy.ref(), name });
  }
  get<F extends RefFieldMap>(
    name: string,
    schema: SchemaRef<F>,
    options: FindStep<F>,
  ): TransactionSymbol<InferRefFields<F>> {
    return this.data("get", name, schema, options);
  }
  create<F extends RefFieldMap>(
    name: string,
    schema: SchemaRef<F>,
    options: {
      set: StepFields<F>;
      missing?: FailureRef;
      scope?: readonly OperationScopeBindingInput[];
    },
  ): TransactionSymbol<InferRefFields<F>> {
    return this.data("create", name, schema, options);
  }
  update<F extends RefFieldMap>(
    name: string,
    schema: SchemaRef<F>,
    options: FindStep<F> & { set: StepFields<F> },
  ): TransactionSymbol<InferRefFields<F>> {
    return this.data("update", name, schema, options);
  }
  delete<F extends RefFieldMap>(
    name: string,
    schema: SchemaRef<F>,
    options: FindStep<F>,
  ): void {
    this.data("delete", name, schema, options);
  }
  emit<T>(
    name: string,
    event: EventRef<T>,
    payload:
      | Readonly<Record<string, TransactionContextValue>>
      | TransactionSymbol<T>,
  ): void {
    this.add({
      name,
      kind: "emit",
      event: event.ref(),
      input: binding(payload),
    });
  }
  private data<F extends RefFieldMap>(
    kind: "get" | "create" | "update" | "delete",
    name: string,
    schema: SchemaRef<F>,
    options: {
      where?: StepFields<F>;
      set?: StepFields<F>;
      missing?: FailureRef;
      scope?: readonly OperationScopeBindingInput[];
    },
  ): TransactionSymbol<InferRefFields<F>> {
    const fields = (values: StepFields<F> | undefined) =>
      Object.entries(values ?? {}).map(([field, value]) => ({
        field,
        value: binding(value),
      }));
    this.add({
      name,
      kind,
      target: schema.ref(),
      select: fields(options.where),
      set: fields(options.set),
      ...(options.missing ? { failure: options.missing.ref() } : {}),
      ...(options.scope
        ? { scope: { bindings: scopeBindingStates(options.scope) } }
        : {}),
      input: { kind: "object", fields: {} },
    });
    return symbol({ kind: "step", step: name });
  }
  require(
    rule: ExpressionRef,
    contexts: Readonly<Record<string, TransactionContextValue>>,
    failure: FailureRef,
  ): void {
    this.add({
      name: `require_${this.names.size}`,
      kind: "require",
      rule: rule.ref(),
      failure: failure.ref(),
      input: binding(contexts),
    });
  }
  evaluate<V extends ValueRef>(
    name: string,
    rule: ExpressionRef,
    contexts: Readonly<Record<string, TransactionContextValue>>,
    output: V,
  ): TransactionSymbol<InferValueRef<V>> {
    this.add({
      name,
      kind: "evaluate",
      rule: rule.ref(),
      input: binding(contexts),
      output: output.ref(),
    });
    return symbol({ kind: "step", step: name });
  }
  branch(
    name: string,
    rule: ExpressionRef,
    contexts: Readonly<Record<string, TransactionContextValue>>,
    yes: (scope: TransactionBuilder<I>) => void,
    no?: (scope: TransactionBuilder<I>) => void,
  ): void {
    const left = new TransactionBuilder(this.input, this.names),
      right = new TransactionBuilder(this.input, this.names);
    yes(left);
    no?.(right);
    this.add({
      name,
      kind: "branch",
      rule: rule.ref(),
      input: binding(contexts),
      steps: left.declarations,
      otherwise: right.declarations,
    });
  }
  savepoint(
    name: string,
    body: (scope: TransactionBuilder<I>) => void,
    options: { recover?: readonly FailureRef[] } = {},
  ): void {
    const scope = new TransactionBuilder(this.input, this.names);
    body(scope);
    this.add({
      name,
      kind: "savepoint",
      input: { kind: "object", fields: {} },
      steps: scope.declarations,
      recover: options.recover?.map((item) => item.ref()) ?? [],
    });
  }
}
export interface TransactionQueryOptions {
  store: string;
  isolation?: TransactionQueryState["isolation"];
  readOnly?: boolean;
}
export class TransactionQueryDeclaration<
  I extends SchemaRef = SchemaRef,
  O extends SchemaRef = SchemaRef,
> extends Declaration<"query"> {
  declare readonly __input: I;
  declare readonly __fields?: O extends SchemaRef<infer F extends RefFieldMap>
    ? F
    : RefFieldMap;
  private inputRef?: SchemaRef;
  private outputRef?: SchemaRef;
  private body: TransactionStepState[] = [];
  private result?: TransactionValueState;
  constructor(private readonly options: TransactionQueryOptions) {
    super("query");
    if (!options.store.trim())
      throw new TypeError("Transaction requires an explicit store");
  }
  input<N extends SchemaRef>(schema: N): TransactionQueryDeclaration<N, O> {
    this.inputRef = schema;
    return this as unknown as TransactionQueryDeclaration<N, O>;
  }
  output<N extends SchemaRef>(schema: N): TransactionQueryDeclaration<I, N> {
    this.outputRef = schema;
    return this as unknown as TransactionQueryDeclaration<I, N>;
  }
  steps(
    configure: (
      tx: TransactionBuilder<InferValueRef<I>>,
    ) => TransactionBinding<InferValueRef<O>>,
  ): this {
    const tx = new TransactionBuilder<InferValueRef<I>>();
    this.result = binding(configure(tx));
    this.body = tx.declarations;
    return this;
  }
  toState(): TransactionQueryState {
    if (!this.inputRef || !this.outputRef || !this.result)
      throw new TypeError("Transaction requires input, output and steps");
    return {
      kind: "query",
      identity: this.identity,
      transaction: true,
      store: this.options.store,
      ...(this.options.isolation === undefined
        ? {}
        : { isolation: this.options.isolation }),
      readOnly: this.options.readOnly ?? false,
      inputSchema: this.inputRef.ref(),
      outputSchema: this.outputRef.ref(),
      steps: this.body,
      result: this.result,
      ...optionalOwner(this._group, this._feature),
    };
  }
}
export function transactionQuery(
  options: TransactionQueryOptions,
): TransactionQueryDeclaration {
  return new TransactionQueryDeclaration(options);
}
