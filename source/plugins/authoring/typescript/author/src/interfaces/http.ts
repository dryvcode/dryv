import type {
  HttpCredentialIssueState,
  HttpCredentialState,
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
      | {
          readonly kind: NamedHttpInputKind;
          readonly name?: undefined;
          readonly exposed?: true;
        },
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
    return { ...state, name: field } as HttpInputState;
  }

  toState(): HttpInputState {
    return this.resolve(undefined);
  }
}

function named(
  kind: NamedHttpInputKind,
  name: string | undefined,
  exposed = false,
): HttpInput {
  const flag = exposed ? ({ exposed: true } as const) : {};
  return name === undefined
    ? new HttpInput({ kind, ...flag })
    : new HttpInput({
        kind,
        name: requireText(name, `${kind} input name`),
        ...flag,
      } as HttpInputState);
}

/** `exposed` allows a sensitive value in the address, for example an emailed link. */
export interface AddressInputOptions {
  readonly exposed?: boolean;
}

/** Path parameter; the name defaults to the bound input field's name. */
export const path = (
  name?: string,
  options: AddressInputOptions = {},
): HttpInput => named("path", name, options.exposed);
/** Query parameter; the name defaults to the bound input field's name. */
export const query = (
  name?: string,
  options: AddressInputOptions = {},
): HttpInput => named("query", name, options.exposed);
export const queryObject = (options: AddressInputOptions = {}): HttpInput =>
  new HttpInput({
    kind: "query-object",
    ...(options.exposed ? { exposed: true } : {}),
  });
export const header = (name?: string): HttpInput => named("header", name);
export const cookie = (name?: string): HttpInput => named("cookie", name);
export const body = (value: Representation = json()): HttpInput =>
  new HttpInput({ kind: "body", representation: value.toState() });
export const multipart = (name?: string): HttpInput => named("multipart", name);
export const form = (name?: string): HttpInput => named("form", name);

export class HttpOutput {
  #state: HttpOutputState;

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

  /**
   * Add a response header: a fixed `{ value }`, or `{ field }` naming a required string field of the output
   * schema (an ETag read from the result, for example).
   */
  header(
    name: string,
    source: { readonly value: string } | { readonly field: string },
  ): this {
    if (!/^[A-Za-z][A-Za-z0-9-]*$/.test(name)) {
      throw new TypeError(
        "response header names are letters, digits and hyphens",
      );
    }
    const existing = this.#state.headers ?? [];
    if (
      existing.some((item) => item.name.toLowerCase() === name.toLowerCase())
    ) {
      throw new TypeError(`duplicate response header ${name}`);
    }
    const text = "value" in source ? source.value : source.field;
    this.#state = {
      ...this.#state,
      headers: [
        ...existing,
        {
          name,
          ...("value" in source
            ? { value: requireText(text, "response header value") }
            : { field: requireText(text, "response header field") }),
        },
      ],
    };
    return this;
  }

  /** Optional output fields that are never written to the response body. */
  exclude(...fields: readonly string[]): this {
    this.#state = {
      ...this.#state,
      exclude: fields.map((field) => requireText(field, "excluded field")),
    };
    return this;
  }

  toState(): HttpOutputState {
    return {
      ...this.#state,
      representations: [...this.#state.representations],
      ...(this.#state.headers === undefined
        ? {}
        : { headers: [...this.#state.headers] }),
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

/** Sends no body, even when the operation has an output. */
export function empty(status = 204): HttpOutput {
  return new HttpOutput(status, []);
}

/** An HTTP-only, secure cookie; `maxAge` is in seconds. */
export const cookieCredential = (
  name: string,
  options: {
    readonly maxAge?: number;
    readonly sameSite?: "lax" | "strict" | "none";
  } = {},
): HttpCredentialState => ({
  kind: "cookie",
  name: requireText(name, "cookie name"),
  sameSite: options.sameSite ?? "lax",
  ...(options.maxAge === undefined ? {} : { maxAge: options.maxAge }),
});

export const bearerCredential = (): HttpCredentialState => ({ kind: "bearer" });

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
  private _auth: HttpCredentialState[] = [];
  private _issue: HttpCredentialIssueState[] = [];
  private _clear: HttpCredentialState[] = [];
  private _origin?: "any";

  /** Accepts only these proofs. */
  auth(...values: readonly HttpCredentialState[]): this {
    this._auth = [...values];
    return this;
  }

  /** Append a cookie binding. Each optional value is issued separately and omitted from the body. */
  issue(value: HttpCredentialState, field: string): this {
    this._issue.push({
      cookie: value,
      field: requireText(field, "issued field"),
    });
    return this;
  }

  clear(value: HttpCredentialState): this {
    this._clear.push(value);
    return this;
  }

  anyOrigin(): this {
    this._origin = "any";
    return this;
  }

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
      ...(this._auth.length === 0 ? {} : { auth: [...this._auth] }),
      ...(this._issue.length === 0 ? {} : { issue: [...this._issue] }),
      ...(this._clear.length === 0 ? {} : { clear: [...this._clear] }),
      ...(this._origin === undefined ? {} : { origin: this._origin }),
    };
  }
}

export function http(
  method: HttpMethod,
  pathValue: string,
): HttpFacetDeclaration {
  return new HttpFacetDeclaration(method, pathValue);
}
