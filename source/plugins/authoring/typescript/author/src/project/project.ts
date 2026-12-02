import {
  ApplicationDeclaration,
  type ApplicationOptions,
} from "#/composition/application";
import type {
  ApplicationState,
  AuthorDeclarationState,
  AuthorInfoState,
  AuthorOriginsState,
  AuthorScopedOrigins,
  AuthorSourceLocation,
  AuthorState,
  GroupState,
  StoreState,
} from "#/contracts/index";
import {
  type GroupDeclaration,
  type GroupOptions,
  group,
} from "#/foundation/group";
import {
  type GroupRegistryName,
  groupRegistryNames,
  requireKey,
  requireScopedKey,
} from "#/project/registry";
import { AUTHOR_REPRESENTATION_VERSION, AUTHOR_VERSION } from "#/version";

export const DRYV_APP_BRAND = Symbol.for("dryv.author.typescript.app");

export interface AppOptions extends ApplicationOptions {
  readonly name: string;
}

type MutableScopedStates = Record<
  GroupRegistryName,
  Record<string, Record<string, AuthorDeclarationState>>
>;
type MutableScopedOrigins = Record<
  GroupRegistryName,
  Record<string, Record<string, AuthorSourceLocation>>
>;

function emptyScopedStates(): MutableScopedStates {
  return Object.fromEntries(
    groupRegistryNames.map((name) => [name, {}]),
  ) as MutableScopedStates;
}

function emptyScopedOrigins(): MutableScopedOrigins {
  return Object.fromEntries(
    groupRegistryNames.map((name) => [name, {}]),
  ) as MutableScopedOrigins;
}

function sorted<T>(
  value: Readonly<Record<string, T>>,
): Readonly<Record<string, T>> {
  return Object.fromEntries(
    Object.entries(value).sort(([a], [b]) => a.localeCompare(b)),
  );
}

function sortedScoped<T>(
  value: Readonly<Record<string, Readonly<Record<string, T>>>>,
): Readonly<Record<string, Readonly<Record<string, T>>>> {
  return Object.fromEntries(
    Object.entries(value)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([groupName, items]) => [groupName, sorted(items)]),
  );
}

export class AppDeclaration extends ApplicationDeclaration {
  readonly [DRYV_APP_BRAND] = true as const;
  readonly #key: string;
  private _info: AuthorInfoState;
  private _infoOrigin: AuthorSourceLocation | undefined;
  private _stores: Record<string, StoreState> = {};
  readonly #groups = new Map<string, GroupDeclaration>();

  constructor(options: AppOptions) {
    super(
      options.description === undefined
        ? {}
        : { description: options.description },
    );
    this.#key = requireScopedKey(options.name, "app name");
    this._info = { title: this.#key, version: "0.1.0" };
  }

  info(
    value: {
      readonly title: string;
      readonly version?: string;
      readonly description?: string;
    },
    origin?: AuthorSourceLocation,
  ): this {
    this._info = {
      title: requireKey(value.title, "info title"),
      version: requireKey(value.version ?? "0.1.0", "info version"),
      ...(value.description === undefined
        ? {}
        : { description: value.description }),
    };
    this._infoOrigin = origin;
    return this;
  }

  override groups(...values: readonly GroupDeclaration[]): this {
    for (const value of values) {
      const name = value.groupName();
      if (this.#groups.has(name) && this.#groups.get(name) !== value) {
        throw new TypeError(`duplicate app group name: ${name}`);
      }
      this.#groups.set(name, value);
    }
    super.groups(...this.#groups.values());
    return this;
  }

  stores(values: Readonly<Record<string, StoreState>>): this {
    for (const [name, value] of Object.entries(values)) {
      requireScopedKey(name, "store name");
      if (this._stores[name] !== undefined)
        throw new TypeError(`duplicate store: ${name}`);
      this._stores[name] = { ...value };
    }
    return this;
  }

  storeDefinitions(): Readonly<Record<string, StoreState>> {
    return this._stores;
  }

  group(options: GroupOptions): GroupDeclaration {
    const value = group(options);
    this.groups(value);
    return value;
  }

  groupDeclarations(): readonly GroupDeclaration[] {
    return [...this.#groups.values()];
  }

  appName(): string {
    return this.#key;
  }

  snapshot(): AuthorState {
    return assembleSnapshot(
      this.#key,
      this._info,
      this._infoOrigin,
      this.#groups,
      { [this.#key]: this.toState() },
      this._stores,
    );
  }
}

function assembleSnapshot(
  key: string,
  info: AuthorInfoState,
  infoOrigin: AuthorSourceLocation | undefined,
  groupValues: ReadonlyMap<string, GroupDeclaration>,
  applications: Readonly<Record<string, ApplicationState>>,
  stores: Readonly<Record<string, StoreState>>,
): AuthorState {
  const groups: Record<string, GroupState> = {};
  const groupOrigins: Record<string, AuthorSourceLocation> = {};
  const states = emptyScopedStates();
  const origins = emptyScopedOrigins();
  const identities = new Map<symbol, string>();

  const remember = (identity: symbol, location: string): void => {
    const prior = identities.get(identity);
    if (prior !== undefined) {
      throw new TypeError(
        `declaration already composed as ${prior}; cannot also compose as ${location}`,
      );
    }
    identities.set(identity, location);
  };

  for (const [name, app] of Object.entries(applications))
    remember(app.identity, `application.${name}`);

  for (const [groupName, groupValue] of [...groupValues].sort(([a], [b]) =>
    a.localeCompare(b),
  )) {
    remember(groupValue.identity, `groups.${groupName}`);
    const groupState = groupValue.toState();
    groups[groupName] = groupState;
    if (groupState.origin !== undefined) {
      groupOrigins[groupName] = groupState.origin;
    }

    for (const registry of groupRegistryNames) {
      const entries = groupValue._entries(registry);
      if (entries.length === 0) continue;
      const groupStates: Record<string, AuthorDeclarationState> = {};
      const groupStateOrigins: Record<string, AuthorSourceLocation> = {};

      for (const [name, declaration] of entries) {
        remember(declaration.identity, `${registry}.${groupName}.${name}`);
        const state = declaration.toState() as AuthorDeclarationState;
        groupStates[name] = state;
        if (state.origin !== undefined) {
          groupStateOrigins[name] = state.origin;
        }
      }

      states[registry][groupName] = groupStates;
      if (Object.keys(groupStateOrigins).length > 0) {
        origins[registry][groupName] = groupStateOrigins;
      }
    }
  }

  const authorOrigins: AuthorOriginsState = {
    ...(infoOrigin === undefined ? {} : { info: infoOrigin }),
    groups: sorted(groupOrigins),
    primitives: sortedScoped(origins.primitives) as AuthorScopedOrigins,
    enums: sortedScoped(origins.enums) as AuthorScopedOrigins,
    composites: sortedScoped(origins.composites) as AuthorScopedOrigins,
    literals: sortedScoped(origins.literals) as AuthorScopedOrigins,
    unions: sortedScoped(origins.unions) as AuthorScopedOrigins,
    records: sortedScoped(origins.records) as AuthorScopedOrigins,
    tuples: sortedScoped(origins.tuples) as AuthorScopedOrigins,
    generics: sortedScoped(origins.generics) as AuthorScopedOrigins,
    temporal: sortedScoped(origins.temporal) as AuthorScopedOrigins,
    schemas: sortedScoped(origins.schemas) as AuthorScopedOrigins,
    queries: sortedScoped(origins.queries) as AuthorScopedOrigins,
    expressions: sortedScoped(origins.expressions) as AuthorScopedOrigins,
    policies: sortedScoped(origins.policies) as AuthorScopedOrigins,
    failures: sortedScoped(origins.failures) as AuthorScopedOrigins,
    events: sortedScoped(origins.events) as AuthorScopedOrigins,
    operations: sortedScoped(origins.operations) as AuthorScopedOrigins,
    views: sortedScoped(origins.views) as AuthorScopedOrigins,
    workflows: sortedScoped(origins.workflows) as AuthorScopedOrigins,
    surfaces: sortedScoped(origins.surfaces) as AuthorScopedOrigins,
    themes: sortedScoped(origins.themes) as AuthorScopedOrigins,
    features: sortedScoped(origins.features) as AuthorScopedOrigins,
    applications: sortedScoped(origins.applications) as AuthorScopedOrigins,
  };

  return {
    representationVersion: AUTHOR_REPRESENTATION_VERSION,
    authorVersion: AUTHOR_VERSION,
    key: key,
    info: { ...info },
    rootApplications: sorted(applications),
    stores: sorted(stores),
    groups: sorted(groups),
    primitives: sortedScoped(states.primitives),
    enums: sortedScoped(states.enums),
    composites: sortedScoped(states.composites),
    literals: sortedScoped(states.literals),
    unions: sortedScoped(states.unions),
    records: sortedScoped(states.records),
    tuples: sortedScoped(states.tuples),
    generics: sortedScoped(states.generics),
    temporal: sortedScoped(states.temporal),
    schemas: sortedScoped(states.schemas),
    queries: sortedScoped(states.queries),
    expressions: sortedScoped(states.expressions),
    policies: sortedScoped(states.policies),
    failures: sortedScoped(states.failures),
    events: sortedScoped(states.events),
    operations: sortedScoped(states.operations),
    views: sortedScoped(states.views),
    workflows: sortedScoped(states.workflows),
    surfaces: sortedScoped(states.surfaces),
    themes: sortedScoped(states.themes),
    features: sortedScoped(states.features),
    applications: sortedScoped(states.applications),
    origins: authorOrigins,
  } as AuthorState;
}

export const DRYV_PROJECT_BRAND = Symbol.for("dryv.author.typescript.project");

export class ProjectDeclaration {
  readonly [DRYV_PROJECT_BRAND] = true as const;
  readonly #key: string;
  private _stores: Record<string, StoreState> = {};
  readonly #apps = new Map<string, AppDeclaration>();
  private _info: AuthorInfoState;
  constructor(options: { readonly name: string }) {
    this.#key = requireScopedKey(options.name, "project name");
    this._info = { title: this.#key, version: "0.1.0" };
  }
  info(value: AuthorInfoState): this {
    this._info = { ...value };
    return this;
  }
  stores(values: Readonly<Record<string, StoreState>>): this {
    for (const [name, value] of Object.entries(values)) {
      requireScopedKey(name, "store name");
      if (this._stores[name] !== undefined)
        throw new TypeError(`duplicate store: ${name}`);
      this._stores[name] = { ...value };
    }
    return this;
  }
  apps(...values: readonly AppDeclaration[]): this {
    for (const app of values) {
      const prior = this.#apps.get(app.appName());
      if (prior !== undefined && prior !== app)
        throw new TypeError(`duplicate project application: ${app.appName()}`);
      this.#apps.set(app.appName(), app);
    }
    return this;
  }
  snapshot(): AuthorState {
    if (this.#apps.size === 0)
      throw new TypeError("project must compose at least one application");
    const groups = new Map<string, GroupDeclaration>();
    const applications: Record<string, ApplicationState> = {};
    const stores: Record<string, StoreState> = { ...this._stores };
    for (const [name, app] of [...this.#apps].sort(([a], [b]) =>
      a.localeCompare(b),
    )) {
      applications[name] = app.toState();
      for (const [storeName, definition] of Object.entries(
        app.storeDefinitions(),
      )) {
        if (
          stores[storeName] !== undefined &&
          JSON.stringify(stores[storeName]) !== JSON.stringify(definition)
        )
          throw new TypeError(`conflicting store: ${storeName}`);
        stores[storeName] = definition;
      }
      for (const value of app.groupDeclarations()) {
        const prior = groups.get(value.groupName());
        if (prior !== undefined && prior !== value) {
          throw new TypeError(
            `conflicting group ${value.groupName()}: ${JSON.stringify(prior.toState().origin ?? null)} and ${JSON.stringify(value.toState().origin ?? null)}`,
          );
        }
        groups.set(value.groupName(), value);
      }
    }
    return assembleSnapshot(
      this.#key,
      this._info,
      undefined,
      groups,
      applications,
      stores,
    );
  }
}

export function isDryvApp(value: unknown): value is AppDeclaration {
  return (
    typeof value === "object" &&
    value !== null &&
    DRYV_APP_BRAND in value &&
    value[DRYV_APP_BRAND] === true
  );
}

export const dryv = Object.freeze({
  project: (options: { readonly name: string }): ProjectDeclaration =>
    new ProjectDeclaration(options),
  group: (options: GroupOptions): GroupDeclaration => group(options),
  app: (options: AppOptions): AppDeclaration => new AppDeclaration(options),
});
