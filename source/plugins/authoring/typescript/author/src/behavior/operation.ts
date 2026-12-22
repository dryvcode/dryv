import {
  type DurationInput,
  resolveDuration,
  resolveRetry,
  type RetryOptions,
} from "#/behavior/duration";
import {
  appliesToWrite,
  type FailureProfile,
  mergeFailureMappings,
} from "#/behavior/failure-profile";
import type { MutationDeclaration } from "#/behavior/persistence";
import { scopeBindingStates } from "#/behavior/scope";
import type { OperationFailureFieldState } from "#/contracts/behavior";
import type {
  AccessState,
  AuditState,
  DeclarationRef,
  ExecutionMode,
  ExecutionState,
  NoteLabelState,
  NoteState,
  HttpFacetState,
  OperationInputState,
  OperationQueryState,
  OperationRoleState,
  OperationScopeBindingState,
  OperationState,
  RetryState,
  RpcFacetState,
  ScheduleFacetState,
  ValueRefState,
  WebSocketFacetState,
} from "#/contracts/index";
import type {
  DatabaseFailureState,
  MutationState,
  OperationCheckState,
} from "#/contracts/persistence";
import { Declaration } from "#/foundation/declaration";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalOrigin,
  optionalOwner,
  optionalSemanticMetadata,
  requireText,
} from "#/foundation/metadata";
import type {
  ArrayOperationOutput,
  EventRef,
  ExpressionRef,
  FailureRef,
  InferRefField,
  InferValueRef,
  InputFieldMap,
  OperationInputRefs,
  OperationInputSpec,
  OperationOutputRef,
  OperationOutputSpec,
  OperationPortRef,
  OperationRef,
  PolicyRef,
  QueryRef,
  RefFieldMap,
  SchemaFieldRef,
  SchemaRef,
  ValueRef,
} from "#/foundation/ref";
import {
  OperationPortRef as OperationPort,
  operationInputRefs,
} from "#/foundation/ref";
import type { FacetDeclaration } from "#/interfaces/facet";

export interface EitherPolicies {
  readonly either: readonly PolicyRef[];
}

/** Passing any one of these policies is enough. */
export function either(
  ...policies: readonly [PolicyRef, PolicyRef, ...PolicyRef[]]
): EitherPolicies {
  return { either: policies };
}

export interface OperationFacetsInput {
  readonly http?: FacetDeclaration;
  readonly websocket?: FacetDeclaration;
  readonly rpc?: FacetDeclaration;
  readonly schedule?: FacetDeclaration;
}

export interface OperationFacetPorts<TInput, TOutput> {
  readonly input: OperationInputRefs<TInput>;
  readonly output: OperationOutputRef<TOutput>;
  readonly inputField: <K extends InputFieldName<TInput>>(
    name: K,
  ) => OperationPortRef<InputFieldValue<TInput, K>, "input">;
}

export interface OperationScopeBindingInput {
  readonly through?: readonly SchemaFieldRef[];
  /** A record matches one of the `anyOf` bindings and every other binding. */
  readonly anyOf?: true;
  readonly target: SchemaFieldRef;
  readonly source: { readonly policy: PolicyRef; readonly name: string };
}

export interface OperationQueryInput {
  readonly parameters?: Readonly<
    Record<
      string,
      OperationPortRef<unknown, "input"> | OperationScopeBindingInput["source"]
    >
  >;
  readonly envelope?: OperationQueryState["envelope"];
  readonly missing?: FailureRef;
}

export class OperationDeclaration<
  TInput extends OperationInputSpec | undefined = undefined,
  TOutput extends OperationOutputSpec | undefined = undefined,
> extends Declaration<"operation"> {
  declare readonly __input?: TInput;
  declare readonly __output?: TOutput;
  private _effects?: import("#/contracts/behavior").OperationEffectsState;
  effects(value: {
    reads?: readonly string[];
    writes?: readonly string[];
    external?: boolean;
    transaction?: "participant" | "forbidden";
  }): this {
    if (value.external && value.transaction === "participant")
      throw new TypeError(
        "Transaction participants cannot perform external effects",
      );
    this._effects = {
      reads: [...new Set(value.reads ?? [])].sort(),
      writes: [...new Set(value.writes ?? [])].sort(),
      external: value.external ?? false,
      transaction: value.transaction ?? "forbidden",
    };
    return this;
  }
  private _description?: string;
  private _role?: OperationRoleState;
  private _tags: string[] = [];
  private _explanations: NoteState[] = [];
  private _input?: OperationInputState;
  private readonly _sensitive = new Set<string>();
  private _output?: ValueRef;
  private _outputArray = false;
  private readonly _streamed: OperationPortRef<unknown, "input" | "output">[] =
    [];

  /** The named inputs, or the output, are sequences that arrive over time. */
  streams(
    ...ports: readonly OperationPortRef<unknown, "input" | "output">[]
  ): this {
    this._streamed.push(...ports);
    return this;
  }
  private _query?: OperationQueryState;
  private _mutation?: MutationState;
  private _checks: OperationCheckState[] = [];
  private readonly failureProfiles: FailureProfile[] = [];

  useFailures(...profiles: readonly FailureProfile[]): this {
    this.failureProfiles.push(...profiles);
    return this;
  }

  private _databaseFailures: DatabaseFailureState[] = [];
  private _failures: FailureRef[] = [];
  private _emits: EventRef[] = [];
  private _emissions: import("#/contracts/index").EventEmissionState[] = [];
  private _authenticated = false;
  private _policies: (PolicyRef | EitherPolicies)[] = [];
  private _scope?: readonly OperationScopeBindingState[];
  private _job?: ExecutionState["job"];
  private _mode: ExecutionMode = "sync";
  private _timeout?: import("#/contracts/index").DurationState;
  private _rateLimits: import("#/contracts/index").RateLimitState[] = [];
  private _cache?: import("#/contracts/index").CacheState;
  private _transaction?: { required: boolean };
  private _retry?: RetryState;
  private _across: DeclarationRef<"schema">[] = [];
  private _failureFields: OperationFailureFieldState[] = [];
  private _approval?: ExecutionState["approval"];
  private _expiry?: ExecutionState["expiry"];
  private _streamLimits?: ExecutionState["stream"];
  private _cost?: "cheap" | "costly";
  private _idempotency?: ExecutionState["idempotency"];
  private _audit?: AuditState;
  private _unknownProperties?: "reject" | "strip" | "keep";
  private _invalidates: OperationRef[] = [];
  private _facets: OperationFacetsInput = {};

  constructor() {
    super("operation");
  }

  description(value: string): this {
    this._description = requireText(value, "operation description");
    return this;
  }

  role(value: OperationRoleState): this {
    this._role = value;
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "operation tags")];
    return this;
  }

  notes(kind: NoteLabelState, text: string): this {
    this._explanations.push(explanation(kind, text, "operation explanation"));
    return this;
  }

  /**
   * The operation's single input, like a component's props: named fields
   * (`.input({ userId: properties.Id, changes: schemas.UpdateUser })`) or one schema
   * (`.input(schemas.UserListQuery)`) whose fields are the input.
   */
  input<const T extends OperationInputSpec>(
    value: T,
  ): OperationDeclaration<T, TOutput> {
    this._input = operationInputState(value);
    return this as unknown as OperationDeclaration<T, TOutput>;
  }

  /** Mark named input fields as secrets; a schema input marks them on its schema fields. */
  sensitiveInput(...names: readonly InputFieldName<TInput>[]): this {
    for (const name of names) this._sensitive.add(name);
    return this;
  }

  /** The operation's single result. */
  output<const T extends ValueRef>(value: T): OperationDeclaration<TInput, T>;
  output<const T extends ValueRef>(
    value: T,
    options: { readonly array: true },
  ): OperationDeclaration<TInput, ArrayOperationOutput<T>>;
  output<const T extends ValueRef>(
    value: T,
    options?: { readonly array: true },
  ): OperationDeclaration<TInput, T | ArrayOperationOutput<T>> {
    this._output = value;
    this._outputArray = options?.array === true;
    return this as unknown as OperationDeclaration<
      TInput,
      T | ArrayOperationOutput<T>
    >;
  }

  /** Bind every effective field from the same registered input schema. */
  queryFromInput<const Input extends TInput>(
    query: QueryRef<RefFieldMap, Input> &
      (TInput extends Input ? unknown : never),
    options: Pick<OperationQueryInput, "envelope" | "missing"> = {},
  ): this {
    this.query(query, options);
    if (this._query) this._query = { ...this._query, bindInputSchema: true };
    return this;
  }

  query(
    query: QueryRef,
    configure:
      | OperationQueryInput
      | ((
          ports: OperationFacetPorts<TInput, TOutput>,
        ) => OperationQueryInput) = {},
  ): this {
    const values =
      typeof configure === "function"
        ? configure({
            input: this.in,
            output: this.out,
            inputField: (name) => this.inputField(name),
          })
        : configure;
    const parameters: Record<
      string,
      OperationQueryState["parameters"][string]
    > = {};
    for (const [name, source] of Object.entries(values.parameters ?? {})) {
      parameters[name] =
        source instanceof OperationPort
          ? { kind: "input", port: source.toState() }
          : {
              kind: "policy",
              source: { policy: source.policy.ref(), name: source.name },
            };
    }
    this._query = {
      query: query.ref(),
      parameters,
      ...(values.envelope === undefined ? {} : { envelope: values.envelope }),
      ...(values.missing === undefined
        ? {}
        : { missing: values.missing.ref() }),
    };
    return this;
  }

  mutation(
    configure:
      | MutationDeclaration
      | ((ports: OperationFacetPorts<TInput, TOutput>) => MutationDeclaration),
  ): this {
    const declaration =
      typeof configure === "function"
        ? configure({
            input: this.in,
            output: this.out,
            inputField: (name) => this.inputField(name),
          })
        : configure;
    this._mutation = declaration.toState();
    return this;
  }

  check(rule: ExpressionRef<boolean>, failure: FailureRef): this {
    this._checks.push({ rule: rule.ref(), failure: failure.ref() });
    return this;
  }

  databaseFailures(...bindings: readonly DatabaseFailureState[]): this {
    this._databaseFailures = [...bindings];
    return this;
  }

  /** Refs to the input: `Op.in.userId`, or `Op.in` for a whole schema input. */
  get in(): OperationInputRefs<TInput> {
    return operationInputRefs(this.ref()) as OperationInputRefs<TInput>;
  }

  /** Ref to the output. */
  get out(): OperationOutputRef<TOutput> {
    return new OperationPort(
      this.ref(),
      "output",
    ) as OperationOutputRef<TOutput>;
  }

  /** Refer to a named field of a whole-schema input without changing its HTTP binding. */
  inputField<K extends InputFieldName<TInput>>(
    name: K,
  ): OperationPortRef<InputFieldValue<TInput, K>, "input"> {
    return new OperationPort(this.ref(), "input", name);
  }

  failures(...values: readonly FailureRef[]): this {
    this._failures = [...values];
    return this;
  }

  emission(
    event: EventRef,
    payload: import("#/contracts/index").ExecutionValueState,
  ): this {
    if (!this._emits.includes(event)) this._emits.push(event);
    this._emissions.push({ event: event.ref(), payload });
    return this;
  }
  emits(...values: readonly EventRef[]): this {
    this._emits = [...values];
    return this;
  }

  authenticated(value = true): this {
    this._authenticated = value;
    return this;
  }

  requires(...values: readonly (PolicyRef | EitherPolicies)[]): this {
    this._policies.push(...values);
    return this;
  }

  /** Work on these owned schemas across owners; needs an authorization policy. */
  across(...schemas: readonly SchemaRef[]): this {
    this._across = schemas.map((value) => value.ref());
    return this;
  }

  scope(...bindings: readonly OperationScopeBindingInput[]): this {
    this._scope = scopeBindingStates(bindings);
    return this;
  }

  /** Return a durable job handle to the authenticated submitter. */
  background(): this {
    this._mode = "async";
    this._job = {
      inspect: "submitter",
      cancel: "submitter",
      progress: "units",
      recovery: "resume-queued",
    };
    return this;
  }

  mode(value: ExecutionMode): this {
    this._mode = value;
    return this;
  }

  async(value = true): this {
    this._mode = value ? "async" : "sync";
    return this;
  }

  timeout(value: DurationInput): this {
    this._timeout = resolveDuration(value, "operation timeout");
    return this;
  }

  /** Add a limit; every declared limit must pass. */
  rateLimit(options: {
    readonly limit: number;
    readonly window: DurationInput;
    readonly key:
      | InputFieldName<TInput>
      | OperationPortRef<unknown, "input">
      | { readonly trusted: string };
  }): this {
    if (!Number.isInteger(options.limit) || options.limit <= 0) {
      throw new TypeError("rate limit must be a positive integer");
    }
    const { key } = options;
    if (
      typeof key === "object" &&
      "trusted" in key &&
      !/^[A-Za-z][A-Za-z0-9_]*$/.test(key.trusted)
    ) {
      throw new TypeError(
        "a trusted value name has letters, digits and underscores",
      );
    }
    this._rateLimits.push({
      limit: options.limit,
      window: resolveDuration(options.window, "rate limit window"),
      key:
        typeof key === "string"
          ? new OperationPort(this.ref(), "input", key).toState()
          : key instanceof OperationPort
            ? key.toState()
            : { trusted: (key as { trusted: string }).trusted },
    });
    return this;
  }

  cache(options: {
    readonly ttl: DurationInput;
    readonly shared?: boolean;
  }): this {
    if (options.shared !== undefined && typeof options.shared !== "boolean")
      throw new TypeError("cache sharing requires a boolean");
    this._cache = {
      ttl: resolveDuration(options.ttl, "cache ttl"),
      shared: options.shared ?? false,
    };
    return this;
  }

  transactional(required = true): this {
    this._transaction = { required };
    return this;
  }

  retry(options: RetryOptions): this {
    this._retry = resolveRetry(options);
    return this;
  }

  /** The named input field a declared failure belongs to. */
  failureField(failure: FailureRef, field: InputFieldName<TInput>): this {
    this._failureFields.push({
      failure: failure.ref(),
      input: new OperationPort(this.ref(), "input", field).toState(),
    });
    return this;
  }

  /** A one-time approval of named inputs for the current caller and target. */
  confirm(
    ...inputs: readonly (
      | InputFieldName<TInput>
      | OperationPortRef<unknown, "input">
    )[]
  ): this {
    if (!inputs.length)
      throw new TypeError("Approval needs at least one input");
    const ports = inputs.map((item) =>
      typeof item === "string"
        ? new OperationPort(this.ref(), "input", item).toState()
        : item.toState(),
    );
    if (
      ports.some(
        (port) =>
          port.direction !== "input" ||
          port.operation.identity !== this.ref().identity,
      )
    )
      throw new TypeError("Approval needs this operation's own inputs");
    this._approval = [...(this._approval ?? []), ...ports];
    return this;
  }

  /** How long an approval decision stays valid. Needs `confirm`. */
  approvalExpiry(value: DurationInput): this {
    this._expiry = resolveDuration(value, "approval expiry");
    return this;
  }

  /** Bounds and endings for the streamed inputs or output. */
  streamLimits(options: {
    readonly messageBytes?: number;
    readonly messages?: number;
    readonly idle?: DurationInput;
    readonly buffer?: number;
    readonly pressure?: "wait" | "fail";
    readonly halfClose?: "allowed" | "refused";
    readonly partial?: "failure" | "end";
    readonly resume?: {
      readonly kind: "reopen" | "cursor";
      readonly cursor?: string;
    };
  }): this {
    const { idle, ...rest } = options;
    if (
      (options.resume?.kind === "cursor") !==
      (options.resume?.cursor !== undefined)
    )
      throw new TypeError(
        "resume names a cursor exactly when its kind is cursor",
      );
    this._streamLimits = {
      ...rest,
      ...(idle === undefined
        ? {}
        : { idle: resolveDuration(idle, "stream idle") }),
    };
    return this;
  }

  /** A planning hint about the work one call does; it never relaxes a bound or access rule. */
  cost(value: "cheap" | "costly"): this {
    this._cost = value;
    return this;
  }

  /** Require an explicit retention time and trusted caller or tenant identity. */
  idempotentBy(
    key:
      | InputFieldName<TInput>
      | OperationPortRef<unknown, "input">
      | { readonly client: true },
    options: {
      readonly boundary:
        | "caller"
        | { readonly policy: PolicyRef; readonly name: string };
      readonly retention: DurationInput;
    },
  ): this {
    const { boundary, retention } = options;
    this._idempotency = {
      key:
        typeof key === "string"
          ? new OperationPort(this.ref(), "input", key).toState()
          : key instanceof OperationPort
            ? key.toState()
            : "client",
      boundary:
        boundary === "caller"
          ? boundary
          : { policy: boundary.policy.ref(), name: boundary.name },
      retention: resolveDuration(retention, "replay retention"),
    };
    return this;
  }

  /** What to do with input properties the contract does not declare. */
  unknownProperties(policy: "reject" | "strip" | "keep"): this {
    this._unknownProperties = policy;
    return this;
  }

  audit(required = true): this {
    this._audit = { required };
    return this;
  }

  invalidates(...values: readonly OperationRef[]): this {
    this._invalidates = [...values];
    return this;
  }

  /** Operation reachability, at most one facet per kind (decision 0012). */
  facets(
    configure:
      | OperationFacetsInput
      | ((ports: OperationFacetPorts<TInput, TOutput>) => OperationFacetsInput),
  ): this {
    const values =
      typeof configure === "function"
        ? configure({
            input: this.in,
            output: this.out,
            inputField: (name) => this.inputField(name),
          })
        : configure;
    for (const [kind, facet] of Object.entries(values)) {
      if (facet !== undefined && facet.toState().kind !== kind) {
        throw new TypeError(`facets.${kind} must be a ${kind} facet`);
      }
    }
    this._facets = { ...values };
    return this;
  }

  override toState(): OperationState {
    const access: AccessState = {
      authenticated: this._authenticated,
      policies: this._policies.map((value) =>
        "either" in value
          ? { either: value.either.map((item) => item.ref()) }
          : value.ref(),
      ),
    };
    const execution: ExecutionState = {
      mode: this._mode,
      ...(this._job === undefined ? {} : { job: this._job }),
      ...(this._timeout === undefined ? {} : { timeout: this._timeout }),
      ...(this._rateLimits.length === 0
        ? {}
        : { rateLimits: this._rateLimits }),
      ...(this._cache === undefined ? {} : { cache: this._cache }),
      ...(this._transaction === undefined
        ? {}
        : { transaction: this._transaction }),
      ...(this._retry === undefined ? {} : { retry: this._retry }),
      ...(this._approval === undefined ? {} : { approval: this._approval }),
      ...(this._expiry === undefined ? {} : { expiry: this._expiry }),
      ...(this._streamLimits === undefined
        ? {}
        : { stream: this._streamLimits }),
      ...(this._idempotency === undefined
        ? {}
        : { idempotency: this._idempotency }),
      ...(this._audit === undefined ? {} : { audit: this._audit }),
      invalidates: this._invalidates.map((value) => value.ref()),
    };
    const facets = {
      ...(this._facets.http === undefined
        ? {}
        : { http: this._facets.http.toState() as HttpFacetState }),
      ...(this._facets.websocket === undefined
        ? {}
        : {
            websocket: this._facets.websocket.toState() as WebSocketFacetState,
          }),
      ...(this._facets.rpc === undefined
        ? {}
        : { rpc: this._facets.rpc.toState() as RpcFacetState }),
      ...(this._facets.schedule === undefined
        ? {}
        : { schedule: this._facets.schedule.toState() as ScheduleFacetState }),
    };
    const profiles = [
      ...(this._feature?._failureProfiles(this._mutation !== undefined) ?? []),
      ...this.failureProfiles,
    ];
    const mutation = this._mutation;
    const database = mergeFailureMappings(
      mutation
        ? profiles
            .flatMap((profile) => profile.databaseMappings)
            .filter(
              (mapping) =>
                appliesToWrite(mapping, mutation.kind) &&
                (!mapping.field ||
                  mapping.field.schema.identity === mutation.target.identity),
            )
        : [],
      this._databaseFailures,
      (mapping) =>
        JSON.stringify([
          mapping.kind,
          mapping.constraint,
          mapping.field?.field,
        ]),
      (a, b) =>
        a.failure.identity === b.failure.identity &&
        a.field?.schema.identity === b.field?.schema.identity,
    ).sort(
      (a, b) =>
        2 * (Number(!!b.constraint) - Number(!!a.constraint)) +
        Number(!!b.field) -
        Number(!!a.field),
    );
    const failures = new Map(
      this._failures.map((failure) => [failure.ref().identity, failure.ref()]),
    );
    if (profiles.length) {
      for (const failure of [
        this._query?.missing,
        mutation?.missing,
        ...this._checks.map((check) => check.failure),
        ...database.map((mapping) => mapping.failure),
      ]) {
        if (failure) failures.set(failure.identity, failure);
      }
      if (facets.http) {
        facets.http = {
          ...facets.http,
          failures: mergeFailureMappings(
            profiles
              .flatMap((profile) => profile.httpMappings)
              .filter((mapping) => failures.has(mapping.failure.identity)),
            facets.http.failures,
            (mapping) => mapping.failure.identity,
            (a, b) =>
              a.status === b.status &&
              JSON.stringify(a.representation) ===
                JSON.stringify(b.representation),
          ),
        };
      }
    }
    return {
      ...(this._unknownProperties === undefined
        ? {}
        : { unknownProperties: this._unknownProperties }),
      identity: this.identity,
      kind: "operation",
      ...(this._role === undefined ? {} : { role: this._role }),
      ...(this._cost === undefined ? {} : { cost: this._cost }),
      ...(this._input === undefined
        ? {}
        : {
            input: streamedFields(
              sensitiveFields(this._input, this._sensitive),
              this._streamed,
            ),
          }),
      ...(this._output === undefined
        ? {}
        : {
            output: {
              value: this._output.ref() as ValueRefState,
              ...(this._outputArray ? { array: true } : {}),
              ...(this._streamed.some(
                (port) => port.toState().direction === "output",
              )
                ? { stream: true }
                : {}),
            },
          }),
      failures: [...failures.values()],
      emits: this._emits.map((value) => value.ref()),
      ...(this._emissions.length ? { emissions: [...this._emissions] } : {}),
      access,
      ...(this._scope === undefined
        ? {}
        : { scope: { bindings: this._scope } }),
      ...(this._query === undefined ? {} : { query: this._query }),
      ...(this._mutation === undefined ? {} : { mutation: this._mutation }),
      ...(this._effects === undefined ? {} : { effects: this._effects }),
      ...(this._checks.length ? { checks: this._checks } : {}),
      ...(this._across.length ? { across: this._across } : {}),
      ...(this._failureFields.length
        ? { failureFields: this._failureFields }
        : {}),
      ...(database.length ? { databaseFailures: database } : {}),
      execution,
      facets,
      ...optionalDescription(this._description),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
    };
  }
}

export function operation(): OperationDeclaration {
  return new OperationDeclaration();
}

export type OperationInput<T> =
  T extends OperationDeclaration<infer I, infer _O>
    ? I
    : T extends OperationRef<infer I, infer _O>
      ? I
      : never;

export type OperationOutput<T> =
  T extends OperationDeclaration<infer _I, infer O>
    ? O
    : T extends OperationRef<infer _I, infer O>
      ? O
      : never;

/** The names of an operation's input fields (the schema's fields for a schema input). */
export type InputFieldName<T> =
  T extends SchemaRef<infer F>
    ? Extract<keyof F, string>
    : T extends InputFieldMap
      ? Extract<keyof T, string>
      : never;

type InputFieldValue<T, K extends PropertyKey> =
  T extends SchemaRef<infer F>
    ? K extends keyof F
      ? InferRefField<F[K]>
      : never
    : K extends keyof T
      ? InferValueRef<T[K]>
      : never;

function isValueRef(value: unknown): value is ValueRef {
  return typeof (value as { ref?: unknown } | null)?.ref === "function";
}

function streamedFields<T extends OperationInputState>(
  input: T,
  ports: readonly OperationPortRef<unknown, "input" | "output">[],
): OperationInputState {
  const names = new Set(
    ports
      .map((port) => port.toState())
      .filter((port) => port.direction === "input")
      .map((port) => port.field),
  );
  if (names.size === 0) return input;
  if (input.kind === "schema") {
    throw new TypeError("Only a named input can be a stream");
  }
  return {
    ...input,
    fields: input.fields.map((field) =>
      names.has(field.name) ? { ...field, stream: true } : field,
    ),
  };
}

function sensitiveFields(
  input: OperationInputState,
  names: ReadonlySet<string>,
): OperationInputState {
  if (names.size === 0) return input;
  const unknown = [...names].filter(
    (name) =>
      input.kind !== "fields" ||
      !input.fields.some((field) => field.name === name),
  );
  if (input.kind !== "fields" || unknown.length > 0) {
    throw new TypeError(
      `sensitiveInput() takes named input fields; not found: ${unknown.join(", ")}`,
    );
  }
  return {
    kind: "fields",
    fields: input.fields.map((field) =>
      names.has(field.name) ? { ...field, sensitive: true } : field,
    ),
  };
}

function operationInputState(value: OperationInputSpec): OperationInputState {
  if (isValueRef(value)) {
    const ref = value.ref();
    if (ref.kind !== "schema") {
      throw new TypeError(
        "a single operation input must be a schema; name other values: .input({ id: properties.Id })",
      );
    }
    return { kind: "schema", schema: ref as DeclarationRef<"schema"> };
  }
  const entries = Object.entries(value);
  if (entries.length === 0)
    throw new TypeError(
      "operation input must declare at least one field; omit .input(...) for an operation without input",
    );
  return {
    kind: "fields",
    fields: entries.map(([name, field]) => {
      requireText(name, "operation input field name");
      if (!isValueRef(field)) {
        throw new TypeError(
          `operation input field ${name} must be a property or schema`,
        );
      }
      return { name, value: field.ref() as ValueRefState };
    }),
  };
}
