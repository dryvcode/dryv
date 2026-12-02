import type {
  HttpFacetState,
  HttpFailureState,
  HttpInputState,
  HttpOutputState,
} from "#/contracts/index";
import type { FailureRef, OperationPortRef } from "#/foundation/ref";
import { requireText } from "#/foundation/metadata";
import type { FacetDeclaration } from "#/interfaces/facet";
import { json, type Representation } from "#/interfaces/representation";

type NamedHttpInputKind =
  | "path"
  | "query"
  | "header"
  | "cookie"
  | "multipart"
  | "form";

export class HttpInput {
  readonly #state:
    | HttpInputState
    | { readonly kind: NamedHttpInputKind; readonly name?: undefined };

  constructor(
    state:
      | HttpInputState
      | { readonly kind: NamedHttpInputKind; readonly name?: undefined },
  ) {
    this.#state = state;
  }

  /** The source, naming it after the bound input field when no name was given. */
  resolve(field: string | undefined): HttpInputState {
    const state = this.#state;
    if ("name" in state && state.name !== undefined)
      return state as HttpInputState;
    if (state.kind === "body" || state.kind === "query-object")
      return state as HttpInputState;
    if (field === undefined) {
      throw new TypeError(
        `${state.kind}() needs a name when it binds a whole input`,
      );
    }
    return { kind: state.kind, name: field } as HttpInputState;
  }

  toState(): HttpInputState {
    return this.resolve(undefined);
  }
}

function named(kind: NamedHttpInputKind, name: string | undefined): HttpInput {
  return name === undefined
    ? new HttpInput({ kind })
    : new HttpInput({
        kind,
        name: requireText(name, `${kind} input name`),
      } as HttpInputState);
}

/** Path parameter; the name defaults to the bound input field's name. */
export const path = (name?: string): HttpInput => named("path", name);
/** Query parameter; the name defaults to the bound input field's name. */
export const query = (name?: string): HttpInput => named("query", name);
export const queryObject = (): HttpInput =>
  new HttpInput({ kind: "query-object" });
export const header = (name?: string): HttpInput => named("header", name);
export const cookie = (name?: string): HttpInput => named("cookie", name);
export const body = (value: Representation = json()): HttpInput =>
  new HttpInput({ kind: "body", representation: value.toState() });
export const multipart = (name?: string): HttpInput => named("multipart", name);
export const form = (name?: string): HttpInput => named("form", name);

export class HttpOutput {
  readonly #state: HttpOutputState;

  constructor(
    status = 200,
    representations: readonly Representation[] = [json()],
  ) {
    if (!Number.isInteger(status) || status < 100 || status > 599) {
      throw new TypeError("HTTP status must be between 100 and 599");
    }
    this.#state = {
      status,
      representations: representations.map((item) => item.toState()),
    };
  }

  toState(): HttpOutputState {
    return {
      ...this.#state,
      representations: [...this.#state.representations],
    };
  }
}

export function respond(
  status = 200,
  ...representations: readonly Representation[]
): HttpOutput {
  return new HttpOutput(
    status,
    representations.length === 0 ? [json()] : representations,
  );
}

export type HttpMethod =
  | "GET"
  | "POST"
  | "PUT"
  | "PATCH"
  | "DELETE"
  | "HEAD"
  | "OPTIONS"
  | "TRACE";

export class HttpFacetDeclaration implements FacetDeclaration {
  readonly #method: HttpMethod;
  readonly #path: string;
  private _description?: string;
  private _inputs: {
    readonly port: OperationPortRef<unknown, "input">;
    readonly source: HttpInput;
  }[] = [];
  private _outputs: {
    readonly port: OperationPortRef<unknown, "output">;
    readonly response: HttpOutput;
  }[] = [];
  private _failures: HttpFailureState[] = [];

  constructor(method: HttpMethod, pathValue: string) {
    this.#method = method;
    this.#path = requireText(pathValue, "HTTP path");
  }

  description(value: string): this {
    this._description = requireText(value, "HTTP facet description");
    return this;
  }

  input(port: OperationPortRef<unknown, "input">, source: HttpInput): this {
    this._inputs.push({ port, source });
    return this;
  }

  output(
    port: OperationPortRef<unknown, "output">,
    response: HttpOutput = respond(),
  ): this {
    this._outputs.push({ port, response });
    return this;
  }

  failure(
    value: FailureRef,
    status: number,
    representationValue?: Representation,
  ): this {
    if (!Number.isInteger(status) || status < 100 || status > 599) {
      throw new TypeError("HTTP failure status must be between 100 and 599");
    }
    this._failures.push({
      failure: value.ref(),
      status,
      ...(representationValue === undefined
        ? {}
        : { representation: representationValue.toState() }),
    });
    return this;
  }

  toState(): HttpFacetState {
    return {
      kind: "http",
      ...(this._description === undefined
        ? {}
        : { description: this._description }),
      method: this.#method,
      path: this.#path,
      inputs: this._inputs.map(({ port, source }) => ({
        port: port.toState(),
        source: source.resolve(port.field),
      })),
      outputs: this._outputs.map(({ port, response }) => ({
        port: port.toState(),
        response: response.toState(),
      })),
      failures: this._failures.map((item) => ({ ...item })),
    };
  }
}

export function http(
  method: HttpMethod,
  pathValue: string,
): HttpFacetDeclaration {
  return new HttpFacetDeclaration(method, pathValue);
}
