import type { PolicyRoleState } from "#/contracts/index";
import type {
  ExplanationKindState,
  ExplanationState,
  PolicyContextState,
  PolicyState,
  PropertyDeclarationKind,
  QueryDomain,
  ValueTargetRef,
} from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import type {
  ExpressionRef,
  OperationRef,
  PolicyRef,
  PropertyRef,
  RefFieldMap,
  SchemaRef,
} from "#/foundation/ref";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  optionalSemanticMetadata,
  requirePresent,
  requireText,
} from "#/foundation/metadata";

export interface PolicyOptions {
  readonly description?: string;
}

export type PolicyValueRef =
  | PropertyRef<PropertyDeclarationKind, unknown, QueryDomain>
  | SchemaRef<RefFieldMap>;

export type PolicyContextInput = Readonly<Record<string, PolicyValueRef>>;

function contextState(
  value: PolicyContextInput,
): Readonly<Record<string, ValueTargetRef>> {
  const result: Record<string, ValueTargetRef> = {};
  for (const key of Object.keys(value).sort()) {
    requireText(key, "policy context name");
    result[key] = requirePresent(value[key], `policy context ${key}`).ref();
  }
  return result;
}

export class PolicyDeclaration extends Declaration<"policy"> {
  private _description?: string;
  private _role?: PolicyRoleState;
  private _requires?: Readonly<Record<string, ValueTargetRef>>;
  private _provides?: Readonly<Record<string, ValueTargetRef>>;
  private _rule?: ExpressionRef<boolean>;
  private _decides?: OperationRef;
  private _custom = false;
  private _includes: PolicyRef[] = [];
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  constructor(options: PolicyOptions = {}) {
    super("policy");
    if (options.description !== undefined) {
      this.description(options.description);
    }
  }

  description(value: string): this {
    this._description = requireText(value, "policy description");
    return this;
  }

  role(value: PolicyRoleState): this {
    this._role = value;
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "policy tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "policy explanation"));
    return this;
  }

  requires<const T extends PolicyContextInput>(value: T): this {
    this._requires = contextState(value);
    return this;
  }

  provides<const T extends PolicyContextInput>(value: T): this {
    this._provides = contextState(value);
    return this;
  }

  rule(value: ExpressionRef<boolean>): this {
    this._rule = value;
    return this;
  }

  /** The read-only operation that decides this policy. */
  decides(value: OperationRef): this {
    this._decides = value;
    return this;
  }

  /** Handwritten logic decides this policy. */
  custom(): this {
    this._custom = true;
    return this;
  }

  /** Passing this policy also passes every included one. */
  includes(...values: readonly PolicyRef[]): this {
    this._includes = [...values];
    return this;
  }

  override toState(): PolicyState {
    const context: PolicyContextState | undefined =
      this._requires === undefined && this._provides === undefined
        ? undefined
        : {
            ...(this._requires === undefined
              ? {}
              : { requires: this._requires }),
            ...(this._provides === undefined
              ? {}
              : { provides: this._provides }),
          };
    return {
      identity: this.identity,
      kind: "policy",
      ...(this._role === undefined ? {} : { role: this._role }),
      ...(context === undefined ? {} : { context }),
      ...(this._rule === undefined ? {} : { rule: this._rule.ref() }),
      ...(this._decides === undefined ? {} : { decides: this._decides.ref() }),
      ...(this._custom ? { custom: true as const } : {}),
      ...(this._includes.length
        ? { includes: this._includes.map((value) => value.ref()) }
        : {}),
      ...optionalDescription(this._description),
      ...optionalOwner(this._group, this._feature),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOrigin(this._origin),
    };
  }
}

export function policy(options: PolicyOptions = {}): PolicyDeclaration {
  return new PolicyDeclaration(options);
}
