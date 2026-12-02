import type { ExplanationKindState, ExplanationState } from "#/contracts/index";
import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type {
  CollectPartState,
  DeclarationRef,
  InvokePartState,
  PartState,
  PresentPartState,
} from "#/contracts/index";
import type { OperationInputSpec, OperationRef } from "#/foundation/ref";
import { OperationPortRef } from "#/foundation/ref";
import type { InputFieldName } from "#/behavior/operation";
import { optionalDescription, requireText } from "#/foundation/metadata";

interface ViewOwner {
  ref(): DeclarationRef<"view">;
  hasContext(name: string): boolean;
}

function semanticPath(value: string, field: string): string {
  const result = requireText(value, field);
  const segments = result.split(".");
  if (segments.some((segment) => !segment)) {
    throw new TypeError(`${field} must not contain empty path segments`);
  }
  return result;
}

function semanticPaths(
  values: readonly string[] | undefined,
  field: string,
): readonly string[] | undefined {
  if (values === undefined) return undefined;
  if (values.length === 0) {
    throw new TypeError(`${field} must be omitted when empty`);
  }
  const normalized = values.map((value) => semanticPath(value, field));
  if (new Set(normalized).size !== normalized.length) {
    throw new TypeError(`${field} paths must be unique`);
  }
  return normalized;
}

export class OutputFrom<T = unknown> {
  readonly #port: OperationPortRef<T, "output">;
  readonly #select: readonly string[] | undefined;

  constructor(port: OperationPortRef<T, "output">, select?: readonly string[]) {
    this.#port = port;
    this.#select = semanticPaths(select, "output selector");
  }

  toState(): PresentPartState["source"] {
    return {
      port: this.#port.toState(),
      ...(this.#select === undefined ? {} : { select: [...this.#select] }),
    };
  }
}

export function outputFrom<T>(
  port: OperationPortRef<T, "output">,
  select?: readonly string[],
): OutputFrom<T> {
  return new OutputFrom(port, select);
}

export class InputFrom<T = unknown> {
  readonly #port: OperationPortRef<T, "input">;
  readonly #collect: readonly string[] | undefined;
  readonly #context: Readonly<Record<string, string>>;

  constructor(
    port: OperationPortRef<T, "input">,
    collect?: readonly string[],
    context: Readonly<Record<string, string>> = {},
  ) {
    this.#port = port;
    this.#collect = semanticPaths(collect, "input collection selector");
    this.#context = Object.fromEntries(
      Object.entries(context).map(([path, name]) => [
        semanticPath(path, "context target path"),
        requireText(name, "view context name"),
      ]),
    );
    if (Object.keys(this.#context).length > 0 && this.#collect === undefined) {
      throw new TypeError(
        "inputFrom context bindings require explicit collected paths",
      );
    }
  }

  toState(view: ViewOwner): CollectPartState["target"] {
    const context = Object.entries(this.#context)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([path, name]) => {
        if (!view.hasContext(name)) {
          throw new TypeError(`unknown view context: ${name}`);
        }
        return { path, context: name };
      });
    return {
      port: this.#port.toState(),
      ...(this.#collect === undefined ? {} : { collect: [...this.#collect] }),
      ...(context.length === 0 ? {} : { context }),
    };
  }
}

export function inputFrom<T>(
  port: OperationPortRef<T, "input">,
  collect?: readonly string[],
  context: Readonly<Record<string, string>> = {},
): InputFrom<T> {
  return new InputFrom(port, collect, context);
}

export abstract class PartDeclaration {
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  private _view?: ViewOwner;

  description(value: string): this {
    this._description = requireText(value, "part description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "explanation"));
    return this;
  }

  attach(view: ViewOwner): void {
    if (this._view !== undefined) {
      throw new TypeError("part is already attached to a view");
    }
    this._view = view;
  }

  protected view(): ViewOwner {
    if (this._view === undefined) {
      throw new TypeError("part must be attached to a view before snapshot");
    }
    return this._view;
  }

  protected descriptionState(): {
    readonly description?: string;
    readonly tags?: readonly string[];
    readonly explanations?: readonly ExplanationState[];
  } {
    return {
      ...optionalDescription(this._description),
      ...optionalSemanticMetadata(this._tags, this._explanations),
    };
  }

  abstract toState(): PartState;
}

export class PresentPartDeclaration extends PartDeclaration {
  readonly #source: OutputFrom;
  private _collection?: "list" | "table";
  private _context: Readonly<Record<string, string>> = {};

  constructor(source: OutputFrom) {
    super();
    this.#source = source;
  }

  collection(value: "list" | "table"): this {
    this._collection = value;
    return this;
  }

  /** Supplies the source operation's input fields from view context: `{ inputField: "contextName" }`. */
  context(bindings: Readonly<Record<string, string>>): this {
    this._context = { ...bindings };
    return this;
  }

  toState(): PresentPartState {
    const view = this.view();
    const source = this.#source.toState();
    const context = Object.entries(this._context)
      .map(([field, name]) => {
        const contextName = requireText(name, "view context name");
        if (!view.hasContext(contextName)) {
          throw new TypeError(`unknown view context: ${contextName}`);
        }
        return {
          target: new OperationPortRef(
            source.port.operation,
            "input",
            requireText(field, "operation input field"),
          ).toState(),
          context: contextName,
        };
      })
      .sort((a, b) =>
        (a.target.field ?? "").localeCompare(b.target.field ?? ""),
      );
    return {
      kind: "present",
      source,
      ...(this._collection === undefined
        ? {}
        : { collection: this._collection }),
      ...(context.length === 0 ? {} : { context }),
      ...this.descriptionState(),
    };
  }
}

export class CollectPartDeclaration extends PartDeclaration {
  readonly #target: InputFrom;
  private _flow?: "inline" | "overlay" | "destination";

  constructor(target: InputFrom) {
    super();
    this.#target = target;
  }

  flow(value: "inline" | "overlay" | "destination"): this {
    this._flow = value;
    return this;
  }

  toState(): CollectPartState {
    return {
      kind: "collect",
      target: this.#target.toState(this.view()),
      ...(this._flow === undefined ? {} : { flow: this._flow }),
      ...this.descriptionState(),
    };
  }
}

export class InvokePartDeclaration<
  TInput extends OperationInputSpec | undefined =
    | OperationInputSpec
    | undefined,
> extends PartDeclaration {
  readonly #operation: OperationRef<TInput>;
  readonly #context: Readonly<Partial<Record<InputFieldName<TInput>, string>>>;
  private _emphasis?: "normal" | "primary" | "danger";

  /** `context` maps the operation's input field names to view context names. */
  constructor(
    operation: OperationRef<TInput>,
    context: Readonly<
      Partial<Record<InputFieldName<TInput>, string>>
    > = {} as Readonly<Partial<Record<InputFieldName<TInput>, string>>>,
  ) {
    super();
    this.#operation = operation;
    this.#context = context;
  }

  emphasis(value: "normal" | "primary" | "danger"): this {
    this._emphasis = value;
    return this;
  }

  toState(): InvokePartState {
    const view = this.view();
    const context = (Object.entries(this.#context) as [string, string][])
      .map(([field, name]) => {
        const contextName = requireText(name, "view context name");
        if (!view.hasContext(contextName)) {
          throw new TypeError(`unknown view context: ${contextName}`);
        }
        return {
          target: new OperationPortRef(
            this.#operation.ref(),
            "input",
            field,
          ).toState(),
          context: contextName,
        };
      })
      .sort((a, b) =>
        (a.target.field ?? "").localeCompare(b.target.field ?? ""),
      );

    return {
      kind: "invoke",
      operation: this.#operation.ref(),
      ...(context.length === 0 ? {} : { context }),
      ...(this._emphasis === undefined ? {} : { emphasis: this._emphasis }),
      ...this.descriptionState(),
    };
  }
}

export const part = Object.freeze({
  present: (source: OutputFrom): PresentPartDeclaration =>
    new PresentPartDeclaration(source),
  collect: (target: InputFrom): CollectPartDeclaration =>
    new CollectPartDeclaration(target),
  invoke: <TInput extends OperationInputSpec | undefined>(
    operation: OperationRef<TInput>,
    context: Readonly<
      Partial<Record<InputFieldName<TInput>, string>>
    > = {} as Readonly<Partial<Record<InputFieldName<TInput>, string>>>,
  ): InvokePartDeclaration<TInput> =>
    new InvokePartDeclaration(operation, context),
});
