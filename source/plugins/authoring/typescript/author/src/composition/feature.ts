import {
  type FailureDefaults,
  FailureProfile,
} from "#/behavior/failure-profile";
import type {
  FeatureState,
  NoteLabelState,
  NoteState,
} from "#/contracts/index";
import type { SchemaFieldMap } from "#/definitions/schemas/field";
import type { SchemaDeclaration } from "#/definitions/schemas/schema";
import type { Declaration } from "#/foundation/declaration";
import { ExecutionScope } from "#/foundation/execution-scope";
import type {
  FeatureOwnedRegistry,
  GroupDeclaration,
} from "#/foundation/group";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalOrigin,
  optionalSemanticMetadata,
  requireText,
} from "#/foundation/metadata";
import type { RefMap } from "#/foundation/ref";
import type { RegistryMap, RegistrySpec } from "#/project/registry";

type PropertyDeclaration =
  | Declaration<"primitive">
  | Declaration<"enum">
  | Declaration<"composite">
  | Declaration<"literal">
  | Declaration<"union">
  | Declaration<"record">
  | Declaration<"tuple">
  | Declaration<"generic">
  | Declaration<"temporal">;

/**
 * A named unit of meaning owned by exactly one Group.
 *
 * A Feature is a registration scope: declarations registered through it belong to the
 * Feature's Group and name the Feature as their owner. Declarations registered directly on
 * the Group have no Feature and are owned by the Group.
 */
export class FeatureDeclaration extends ExecutionScope<"feature"> {
  private _description?: string;
  private moduleScope?: string;

  /** @internal Set by the group when registering this feature. */
  withinScope(name: string): this {
    this.moduleScope = requireText(name, "module scope");
    return this;
  }
  private _tags: string[] = [];
  private _explanations: NoteState[] = [];

  private readonly profiles: FailureProfile[] = [];
  private readonly writeProfiles: FailureProfile[] = [];

  failureDefaults(
    ...defaults: readonly (FailureProfile | FailureDefaults)[]
  ): this {
    for (const value of defaults) {
      if (value instanceof FailureProfile) this.profiles.push(value);
      else if (value.writes) this.writeProfiles.push(value.writes);
    }
    return this;
  }

  _failureProfiles(write: boolean): readonly FailureProfile[] {
    return write ? [...this.profiles, ...this.writeProfiles] : this.profiles;
  }

  constructor() {
    super("feature");
  }

  description(value: string): this {
    this._description = requireText(value, "feature description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "feature tags")];
    return this;
  }

  notes(kind: NoteLabelState, text: string): this {
    this._explanations.push(explanation(kind, text, "feature explanation"));
    return this;
  }

  #owner(): GroupDeclaration {
    if (this._group === undefined) {
      throw new TypeError(
        "Feature must be registered on a Group before it can own declarations",
      );
    }
    return this._group;
  }

  #register<R extends FeatureOwnedRegistry, T extends RegistryMap<R>>(
    registry: R,
    values: T,
  ): RefMap<T> {
    return this.#owner()._registerOwned(registry, values, this);
  }

  properties<T extends Readonly<Record<string, PropertyDeclaration>>>(
    values: T,
  ): RefMap<T> {
    return this.#owner().properties(values, this);
  }

  schemas<
    T extends Readonly<
      Record<string, SchemaDeclaration<SchemaFieldMap, SchemaFieldMap>>
    >,
  >(values: T): RefMap<T> {
    return this.#register(
      "schemas",
      values as RegistryMap<"schemas">,
    ) as RefMap<T>;
  }

  expressions<T extends RegistryMap<"expressions">>(values: T): RefMap<T> {
    return this.#register("expressions", values);
  }

  policies<T extends RegistryMap<"policies">>(values: T): RefMap<T> {
    return this.#register("policies", values);
  }

  failures<T extends RegistryMap<"failures">>(values: T): RefMap<T> {
    return this.#register("failures", values);
  }

  events<T extends RegistryMap<"events">>(values: T): RefMap<T> {
    return this.#register("events", values);
  }

  operations<T extends RegistryMap<"operations">>(values: T): RefMap<T> {
    return this.#register("operations", values);
  }

  queries<T extends RegistryMap<"queries">>(values: T): RefMap<T> {
    return this.#register("queries", values);
  }

  operation<D extends RegistrySpec["operations"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.operations({ [name]: declaration })[name] as RefMap<{
      readonly value: D;
    }>["value"];
  }

  views<T extends RegistryMap<"views">>(values: T): RefMap<T> {
    return this.#register("views", values);
  }

  workflows<T extends RegistryMap<"workflows">>(values: T): RefMap<T> {
    return this.#register("workflows", values);
  }

  override toState(): FeatureState {
    if (this._group === undefined) {
      throw new TypeError("Feature must be registered on a Group");
    }
    return {
      identity: this.identity,
      kind: "feature",
      ...(this.moduleScope === undefined
        ? {}
        : { moduleScope: this.moduleScope }),
      ...this.executionDefaults(),
      group: this._group.ref(),
      ...optionalDescription(this._description),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOrigin(this._origin),
    };
  }
}

export function feature(): FeatureDeclaration {
  return new FeatureDeclaration();
}
