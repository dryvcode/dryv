import { FeatureDeclaration } from "#/composition/feature";
import type {
  DeclarationKind,
  GroupState,
  NoteLabelState,
  NoteState,
  ScopeFacetsState,
} from "#/contracts/index";
import type { SchemaFieldMap } from "#/definitions/schemas/field";
import {
  schema as newSchema,
  type SchemaDeclaration,
} from "#/definitions/schemas/schema";
import type { Declaration } from "#/foundation/declaration";
import { ExecutionScope } from "#/foundation/execution-scope";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalOrigin,
  optionalSemanticMetadata,
  requirePresent,
  requireText,
} from "#/foundation/metadata";
import { createRef, PolicyRef, type Ref, type RefMap } from "#/foundation/ref";
import {
  normalizeScopeFacets,
  type ScopeFacetsInput,
} from "#/foundation/scope";
import {
  expectedKinds,
  type GroupRegistryName,
  type RegistryMap,
  type RegistrySpec,
  requireScopedKey,
} from "#/project/registry";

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

/** Registries whose declarations a Feature may own (see decision 0011). */
export type FeatureOwnedRegistry =
  | "schemas"
  | "queries"
  | "expressions"
  | "policies"
  | "failures"
  | "events"
  | "operations"
  | "views"
  | "workflows";

export interface GroupOptions {
  readonly name: string;
}

function propertyRegistry(
  kind: PropertyDeclaration["kind"],
): GroupRegistryName {
  switch (kind) {
    case "primitive":
      return "primitives";
    case "enum":
      return "enums";
    case "composite":
      return "composites";
    case "literal":
      return "literals";
    case "union":
      return "unions";
    case "record":
      return "records";
    case "tuple":
      return "tuples";
    case "generic":
      return "generics";
    case "temporal":
      return "temporal";
  }
}

export class GroupDeclaration extends ExecutionScope<"group"> {
  readonly #name: string;
  private _parent?: GroupDeclaration;
  private _description?: string;
  private _policies: PolicyRef[] = [];
  private _scopeFacets?: ScopeFacetsState;
  private _tags: string[] = [];
  private _explanations: NoteState[] = [];
  readonly #registries: {
    [R in GroupRegistryName]: Map<string, RegistrySpec[R]>;
  };
  readonly #identities = new Map<
    symbol,
    { readonly registry: GroupRegistryName; readonly name: string }
  >();

  constructor(options: GroupOptions) {
    super("group");
    this.#name = options.name
      .split(".")
      .map((part) => requireScopedKey(part, "group name component"))
      .join(".");
    this.#registries = {
      primitives: new Map(),
      enums: new Map(),
      composites: new Map(),
      literals: new Map(),
      unions: new Map(),
      records: new Map(),
      tuples: new Map(),
      generics: new Map(),
      temporal: new Map(),
      schemas: new Map(),
      queries: new Map(),
      expressions: new Map(),
      policies: new Map(),
      failures: new Map(),
      events: new Map(),
      operations: new Map(),
      views: new Map(),
      workflows: new Map(),
      surfaces: new Map(),
      themes: new Map(),
      features: new Map(),
      applications: new Map(),
    };
  }

  groupName(): string {
    return this.#name;
  }

  parent(value: GroupDeclaration): this {
    if (value === this) throw new TypeError("group cannot be its own parent");
    this._parent = value;
    return this;
  }

  description(value: string): this {
    this._description = requireText(value, "group description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "group tags")];
    return this;
  }

  notes(kind: NoteLabelState, text: string): this {
    this._explanations.push(explanation(kind, text, "group explanation"));
    return this;
  }

  #register<R extends GroupRegistryName, T extends RegistryMap<R>>(
    registry: R,
    values: T,
    owner?: FeatureDeclaration,
  ): RefMap<T> {
    const expected = expectedKinds[registry];
    const refs: Record<string, Ref<DeclarationKind>> = {};
    for (const [name, declaration] of Object.entries(values).sort(([a], [b]) =>
      a.localeCompare(b),
    )) {
      requireScopedKey(name, `${registry} registration name`);
      if (declaration.kind !== expected) {
        throw new TypeError(
          `invalid ${registry} registration for ${name}: expected ${expected}, received ${declaration.kind}`,
        );
      }
      if (this.#registries[registry].has(name)) {
        throw new TypeError(
          `duplicate ${this.#name}.${registry} registration name: ${name}`,
        );
      }
      const prior = this.#identities.get(declaration.identity);
      if (prior !== undefined) {
        throw new TypeError(
          `declaration already registered as ${this.#name}.${prior.registry}.${prior.name}; cannot also register as ${registry}.${name}`,
        );
      }
      declaration._registerGroup(this, `${this.#name}.${name}`);
      if (owner !== undefined) declaration._registerFeature(owner);
      this.#registries[registry].set(name, declaration);
      this.#identities.set(declaration.identity, { registry, name });
      refs[name] = createRef(declaration) as Ref<DeclarationKind>;
    }
    return refs as RefMap<T>;
  }

  properties<T extends Readonly<Record<string, PropertyDeclaration>>>(
    values: T,
    owner?: FeatureDeclaration,
  ): RefMap<T> {
    const refs: Record<string, Ref<DeclarationKind>> = {};
    for (const [name, declaration] of Object.entries(values).sort(([a], [b]) =>
      a.localeCompare(b),
    )) {
      const registry = propertyRegistry(declaration.kind);
      const registered = this.#register(
        registry,
        {
          [name]: declaration,
        } as RegistryMap<typeof registry>,
        owner,
      ) as Readonly<Record<string, Ref<DeclarationKind>>>;
      refs[name] = requirePresent(
        registered[name],
        `registered declaration ${name}`,
      );
    }
    return refs as RefMap<T>;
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

  policies<T extends RegistryMap<"policies">>(values: T): RefMap<T>;
  policies(...values: PolicyRef[]): this;
  policies(
    first?: RegistryMap<"policies"> | PolicyRef,
    ...rest: PolicyRef[]
  ): RefMap<RegistryMap<"policies">> | this {
    if (first === undefined || first instanceof PolicyRef) {
      this._policies = first === undefined ? [] : [first, ...rest];
      return this;
    }
    if (rest.length > 0) {
      throw new TypeError(
        "policy registration cannot include scope policy refs",
      );
    }
    return this.#register("policies", first);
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

  views<T extends RegistryMap<"views">>(values: T): RefMap<T> {
    return this.#register("views", values);
  }

  workflows<T extends RegistryMap<"workflows">>(values: T): RefMap<T> {
    return this.#register("workflows", values);
  }

  facets(value: ScopeFacetsInput): this {
    this._scopeFacets = normalizeScopeFacets(value);
    return this;
  }

  surfaces<T extends RegistryMap<"surfaces">>(values: T): RefMap<T> {
    return this.#register("surfaces", values);
  }

  themes<T extends RegistryMap<"themes">>(values: T): RefMap<T> {
    return this.#register("themes", values);
  }

  features<T extends RegistryMap<"features">>(values: T): RefMap<T> {
    return this.#register("features", values);
  }

  /** @internal The registered name of a declaration in this Group, when it has one. */
  _registeredName(
    declaration: Declaration<DeclarationKind>,
  ): string | undefined {
    return this.#identities.get(declaration.identity)?.name;
  }

  /**
   * Create and register one Schema in this Group in a single step. The name is the registered
   * name; the returned declaration stays chainable (`.extends`, `.rule`, `.facets` ...).
   */
  schema<const T extends SchemaFieldMap>(
    name: string,
    fieldsValue: T,
  ): SchemaDeclaration<T, T> {
    const declaration = newSchema(fieldsValue);
    this.#register("schemas", {
      [name]: declaration,
    } as RegistryMap<"schemas">);
    return declaration;
  }

  /** Register one Property in this Group and return its ref. */
  property<D extends PropertyDeclaration>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.properties({ [name]: declaration } as Readonly<
      Record<string, D>
    >)[name] as RefMap<{ readonly value: D }>["value"];
  }

  /** Register one Expression in this Group and return its ref. */
  expression<D extends RegistrySpec["expressions"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("expressions", { [name]: declaration })[
      name
    ] as RefMap<{ readonly value: D }>["value"];
  }

  /** Register one Policy in this Group and return its ref. */
  policy<D extends RegistrySpec["policies"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("policies", { [name]: declaration })[name] as RefMap<{
      readonly value: D;
    }>["value"];
  }

  /** Register one Failure in this Group and return its ref. */
  failure<D extends RegistrySpec["failures"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("failures", { [name]: declaration })[name] as RefMap<{
      readonly value: D;
    }>["value"];
  }

  /** Register one Event in this Group and return its ref. */
  event<D extends RegistrySpec["events"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("events", { [name]: declaration })[name] as RefMap<{
      readonly value: D;
    }>["value"];
  }

  /** Register one Operation in this Group and return its ref. */
  operation<D extends RegistrySpec["operations"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("operations", { [name]: declaration })[
      name
    ] as RefMap<{ readonly value: D }>["value"];
  }

  /** Register one View in this Group and return its ref. */
  view<D extends RegistrySpec["views"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("views", { [name]: declaration })[name] as RefMap<{
      readonly value: D;
    }>["value"];
  }

  /** Register one Workflow in this Group and return its ref. */
  workflow<D extends RegistrySpec["workflows"]>(
    name: string,
    declaration: D,
  ): RefMap<{ readonly value: D }>["value"] {
    return this.#register("workflows", { [name]: declaration })[
      name
    ] as RefMap<{ readonly value: D }>["value"];
  }

  /** Register one Feature in this Group and return it as a registration scope. */
  feature(name: string, options?: { scope?: string }): FeatureDeclaration {
    const declaration = new FeatureDeclaration();
    if (options?.scope !== undefined) declaration.withinScope(options.scope);
    this.#register("features", {
      [name]: declaration,
    } as RegistryMap<"features">);
    return declaration;
  }

  /**
   * @internal Register declarations owned by a Feature of this Group.
   * Registration names stay group-scoped; the Feature is the declaration's owner.
   */
  _registerOwned<R extends FeatureOwnedRegistry, T extends RegistryMap<R>>(
    registry: R,
    values: T,
    owner: FeatureDeclaration,
  ): RefMap<T> {
    return this.#register(registry, values, owner);
  }

  applications<T extends RegistryMap<"applications">>(values: T): RefMap<T> {
    return this.#register("applications", values);
  }

  _entries<R extends GroupRegistryName>(
    registry: R,
  ): readonly (readonly [string, RegistrySpec[R]])[] {
    return [...this.#registries[registry]].sort(([a], [b]) =>
      a.localeCompare(b),
    );
  }

  override toState(): GroupState {
    return {
      identity: this.identity,
      kind: "group",
      ...this.executionDefaults(),
      ...(this._parent === undefined ? {} : { parent: this._parent.ref() }),
      policies: this._policies.map((value) => value.ref()),
      ...(this._scopeFacets === undefined ? {} : { facets: this._scopeFacets }),
      ...optionalDescription(this._description),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOrigin(this._origin),
    };
  }
}

export function group(options: GroupOptions): GroupDeclaration {
  return new GroupDeclaration(options);
}

/**
 * Merge registration maps (for example one operation map per module) into one. A name that appears in two maps
 * is an error, not a silent overwrite as an object spread would be.
 */
export function mergeRegistrations<T extends Readonly<Record<string, unknown>>>(
  ...maps: readonly T[]
): T {
  const merged: Record<string, unknown> = {};
  maps.forEach((map, position) => {
    for (const [name, value] of Object.entries(map)) {
      if (Object.hasOwn(merged, name)) {
        throw new TypeError(
          `duplicate registration name ${JSON.stringify(name)} (again in map ${position + 1})`,
        );
      }
      merged[name] = value;
    }
  });
  return merged as T;
}
