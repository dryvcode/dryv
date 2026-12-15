import type {
  ApplicationState,
  ConsumedOperationState,
  DeclarationRef,
  ExplanationKindState,
  ExplanationState,
  ScopeFacetsState,
} from "#/contracts/index";
import { ExecutionScope } from "#/foundation/execution-scope";
import type { GroupDeclaration } from "#/foundation/group";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalGroup,
  optionalOrigin,
  optionalSemanticMetadata,
  requireText,
} from "#/foundation/metadata";
import type {
  OperationRef,
  PolicyRef,
  SurfaceRef,
  ThemeRef,
  ViewRef,
} from "#/foundation/ref";
import {
  normalizeScopeFacets,
  type ScopeFacetsInput,
} from "#/foundation/scope";

export interface ApplicationOptions {
  readonly description?: string;
}

export class ApplicationDeclaration extends ExecutionScope<"application"> {
  private _execution?: ApplicationState["execution"];
  private _description?: string;
  private _storeAccess: { store: string; read: boolean; write: boolean }[] = [];
  private _provides: OperationRef[] = [];
  private _relays: ApplicationState["relays"];
  private _consumes: ConsumedOperationState[] = [];
  private _groups: DeclarationRef<"group">[] = [];
  private _policies: PolicyRef[] = [];
  private _scopeFacets?: ScopeFacetsState;
  private _surfaces: SurfaceRef[] = [];
  private _theme?: ThemeRef;
  private _destinations: Record<
    string,
    { readonly view: ViewRef; readonly presentation?: string }
  > = {};
  private _transitions: Record<
    string,
    {
      readonly from: string;
      readonly to: string;
      readonly operation?: OperationRef;
      readonly kind: "replace" | "overlay";
    }
  > = {};
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  constructor(options: ApplicationOptions = {}) {
    super("application");
    if (options.description !== undefined) {
      this.description(options.description);
    }
  }

  execution(
    store: string,
    ...workflows: readonly import("#/foundation/ref").WorkflowRef[]
  ): this {
    this._execution = {
      store: requireText(store, "execution store"),
      workflows: workflows.map((item) => item.ref()),
    };
    return this;
  }
  description(value: string): this {
    this._description = requireText(value, "application description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "application tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "application explanation"));
    return this;
  }

  groups(...values: readonly GroupDeclaration[]): this {
    this._groups = values.map((value) => value.ref());
    return this;
  }

  accessStore(
    store: string,
    access: { readonly read?: boolean; readonly write?: boolean } = {},
  ): this {
    this._storeAccess.push({
      store: requireText(store, "store name"),
      read: access.read ?? true,
      write: access.write ?? false,
    });
    return this;
  }

  provides(...values: readonly OperationRef[]): this {
    this._provides.push(...values);
    return this;
  }

  /** Forward only these operations. Provider checks still apply. */
  relays(
    provider: ApplicationDeclaration,
    operations: readonly OperationRef[],
    options: { readonly policies: readonly PolicyRef[] },
  ): this {
    if (provider === this || !operations.length || !options.policies.length)
      throw new TypeError(
        "A relay needs another application, operations and policies",
      );
    const policies = options.policies.map((item) => item.ref());
    this._relays = [
      ...(this._relays ?? []),
      ...operations.map((operation) => ({
        application: provider.ref(),
        operation: operation.ref(),
        policies,
      })),
    ];
    return this;
  }

  consumes(
    provider: ApplicationDeclaration,
    ...values: readonly OperationRef[]
  ): this {
    this._consumes.push(
      ...values.map((operation) => ({
        application: provider.ref(),
        operation: operation.ref(),
      })),
    );
    return this;
  }

  policies(...values: readonly PolicyRef[]): this {
    this._policies = [...values];
    return this;
  }

  facets(value: ScopeFacetsInput): this {
    this._scopeFacets = normalizeScopeFacets(value);
    return this;
  }

  surfaces(...values: readonly SurfaceRef[]): this {
    this._surfaces = [...values];
    return this;
  }

  theme(value: ThemeRef): this {
    this._theme = value;
    return this;
  }

  destination(
    name: string,
    view: ViewRef,
    options: { readonly presentation?: string } = {},
  ): this {
    const key = requireText(name, "destination name");
    if (this._destinations[key] !== undefined) {
      throw new TypeError(`duplicate application destination: ${key}`);
    }
    this._destinations[key] = {
      view,
      ...(options.presentation === undefined
        ? {}
        : {
            presentation: requireText(
              options.presentation,
              "destination presentation",
            ),
          }),
    };
    return this;
  }

  transition(
    name: string,
    from: string,
    to: string,
    options: {
      readonly operation?: OperationRef;
      readonly kind?: "replace" | "overlay";
    } = {},
  ): this {
    const key = requireText(name, "transition name");
    if (this._transitions[key] !== undefined) {
      throw new TypeError(`duplicate application transition: ${key}`);
    }
    this._transitions[key] = {
      from: requireText(from, "transition source"),
      to: requireText(to, "transition target"),
      ...(options.operation === undefined
        ? {}
        : { operation: options.operation }),
      kind: options.kind ?? "replace",
    };
    return this;
  }

  override toState(): ApplicationState {
    return {
      identity: this.identity,
      kind: "application",
      ...this.executionDefaults(),
      groups: [...this._groups],
      stores: [...this._storeAccess],
      ...(this._execution === undefined ? {} : { execution: this._execution }),
      provides: this._provides.map((value) => value.ref()),
      consumes: [...this._consumes],
      ...(this._relays ? { relays: [...this._relays] } : {}),
      policies: this._policies.map((value) => value.ref()),
      ...(this._scopeFacets === undefined ? {} : { facets: this._scopeFacets }),
      surfaces: this._surfaces.map((value) => value.ref()),
      ...(this._theme === undefined ? {} : { theme: this._theme.ref() }),
      destinations: Object.fromEntries(
        Object.entries(this._destinations)
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([name, destination]) => [
            name,
            {
              view: destination.view.ref(),
              ...(destination.presentation === undefined
                ? {}
                : { presentation: destination.presentation }),
            },
          ]),
      ),
      transitions: Object.fromEntries(
        Object.entries(this._transitions)
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([name, transition]) => [
            name,
            {
              from: transition.from,
              to: transition.to,
              ...(transition.operation === undefined
                ? {}
                : { operation: transition.operation.ref() }),
              kind: transition.kind,
            },
          ]),
      ),
      ...optionalDescription(this._description),
      ...optionalGroup(this._group),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOrigin(this._origin),
    };
  }
}

export function application(
  options: ApplicationOptions = {},
): ApplicationDeclaration {
  return new ApplicationDeclaration(options);
}
