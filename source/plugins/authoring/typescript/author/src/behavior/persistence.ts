import type {
  AssignmentState,
  CanonicalValue,
  DatabaseFailureState,
  MutationFieldState,
  MutationState,
} from "#/contracts/index";
import type {
  FailureRef,
  OperationPortRef,
  PolicyRef,
  SchemaFieldRef,
  SchemaRef,
} from "#/foundation/ref";

export class Assignment<T = unknown> {
  declare readonly __value?: T;
  constructor(readonly state: AssignmentState) {}
}
export function assign<T>(
  field: SchemaFieldRef<T>,
  source: Assignment<NoInfer<T>>,
): MutationFieldState {
  return { field: field.toState(), value: source.state };
}
export const fromInput = <T>(
  port: OperationPortRef<T, "input">,
): Assignment<Exclude<T, undefined>> =>
  new Assignment({ kind: "input", port: port.toState() });
export const fromPolicy = (
  policy: PolicyRef,
  name: string,
): Assignment<never> =>
  new Assignment({ kind: "policy", policy: policy.ref(), name });
export const literalAssignment = <T extends CanonicalValue>(
  value: T,
): Assignment<T> => new Assignment({ kind: "literal", value });
export const generatedUuid = (): Assignment<string> =>
  new Assignment({ kind: "uuid" });
export const currentInstant = (): Assignment<string> =>
  new Assignment({ kind: "now" });
/** `field = field + by` in an update (a version bump, a counter). */
export const increment = (by = 1): Assignment<number> => {
  if (!Number.isInteger(by) || by === 0) {
    throw new TypeError("an increment must be a nonzero integer");
  }
  return new Assignment({ kind: "increment", by });
};
export const defaultAssignment = (): Assignment<never> =>
  new Assignment({ kind: "default" });

export class MutationDeclaration {
  #state: MutationState;
  constructor(kind: MutationState["kind"], target: SchemaRef) {
    this.#state = { kind, target: target.ref(), select: [], set: [] };
  }
  select(...fields: readonly MutationFieldState[]): this {
    this.#state = { ...this.#state, select: fields };
    return this;
  }
  set(...fields: readonly MutationFieldState[]): this {
    this.#state = { ...this.#state, set: fields };
    return this;
  }
  returning(schema: SchemaRef, envelope?: string): this {
    this.#state = {
      ...this.#state,
      returning: schema.ref(),
      ...(envelope === undefined ? {} : { envelope }),
    };
    return this;
  }
  onConflict(action: "ignore" | "update"): this {
    this.#state = { ...this.#state, onConflict: action };
    return this;
  }
  succeedIfMissing(): this {
    this.#state = { ...this.#state, onMissing: "succeed" };
    return this;
  }
  missing(failure: FailureRef): this {
    this.#state = { ...this.#state, missing: failure.ref() };
    return this;
  }
  toState(): MutationState {
    return this.#state;
  }
}
export const mutation = {
  create: (target: SchemaRef) => new MutationDeclaration("create", target),
  update: (target: SchemaRef) => new MutationDeclaration("update", target),
  delete: (target: SchemaRef) => new MutationDeclaration("delete", target),
  softDelete: (target: SchemaRef) =>
    new MutationDeclaration("soft-delete", target),
};
export function databaseFailure(
  kind: DatabaseFailureState["kind"],
  failure: FailureRef,
  options?: { readonly field?: SchemaFieldRef; readonly constraint?: string },
): DatabaseFailureState {
  return {
    kind,
    failure: failure.ref(),
    ...(options?.field === undefined ? {} : { field: options.field.toState() }),
    ...(options?.constraint === undefined
      ? {}
      : { constraint: options.constraint }),
  };
}
