import type {
  AuthorScopedOrigins,
  AuthorSourceLocation,
  AuthorState,
} from "@dryvcode/author";
import { requirePresent } from "#/errors";
import { compileEvent } from "#/mapping/behavior/event";
import { compileFailure } from "#/mapping/behavior/failure";
import { compileOperation } from "#/mapping/behavior/operation";
import { compilePolicy } from "#/mapping/behavior/policy";
import { compileApplication } from "#/mapping/composition/application";
import { compileFeature } from "#/mapping/composition/feature";
import { compileTheme } from "#/mapping/composition/theme";
import { RegistryIndex } from "#/mapping/context/resolver";
import { compileExpression } from "#/mapping/definitions/expressions";
import {
  compileComposite,
  compileEnum,
  compileGeneric,
  compileLiteral,
  compilePrimitive,
  compileRecord,
  compileTemporal,
  compileTuple,
  compileUnion,
} from "#/mapping/definitions/properties";
import { compileQuery } from "#/mapping/definitions/queries";
import { compileSchema } from "#/mapping/definitions/schemas";
import { compileView } from "#/mapping/interaction/view";
import { compileSurface } from "#/mapping/interfaces/surface";
import { qualify } from "#/mapping/naming";
import { compileWorkflow } from "#/mapping/orchestration/workflow";
import {
  ref,
  scopeFacets,
  semanticMetadata,
  sortedRefs,
} from "#/mapping/shared";
import type {
  CanonicalRecord,
  JsonObject,
  JsonValue,
  ProtocolSourceLocation,
} from "#/protocol/contracts";

function source(
  value: AuthorSourceLocation | undefined,
  fallback: ProtocolSourceLocation,
): ProtocolSourceLocation {
  return value === undefined
    ? fallback
    : {
        path: value.path,
        ...(value.line === undefined ? {} : { line: value.line }),
        ...(value.column === undefined ? {} : { column: value.column }),
      };
}

function append<T>(
  records: CanonicalRecord[],
  kind: CanonicalRecord["kind"],
  values: Readonly<Record<string, T>>,
  origins: Readonly<Record<string, AuthorSourceLocation>>,
  fallback: ProtocolSourceLocation,
  compile: (value: T) => JsonObject,
): void {
  for (const name of Object.keys(values).sort()) {
    records.push({
      kind,
      name,
      value: compile(requirePresent(values[name], `${kind}.${name}`)),
      source: source(origins[name], fallback),
    });
  }
}

function appendScoped<T>(
  records: CanonicalRecord[],
  kind: CanonicalRecord["kind"],
  values: Readonly<Record<string, Readonly<Record<string, T>>>>,
  origins: AuthorScopedOrigins,
  fallback: ProtocolSourceLocation,
  compile: (value: T) => JsonObject,
): void {
  for (const groupName of Object.keys(values).sort()) {
    const groupValues = requirePresent(
      values[groupName],
      `${kind}.${groupName}`,
    );
    const groupOrigins = origins[groupName] ?? {};
    for (const localName of Object.keys(groupValues).sort()) {
      records.push({
        kind,
        name: qualify(groupName, localName),
        value: compile(
          requirePresent(
            groupValues[localName],
            `${kind}.${groupName}.${localName}`,
          ),
        ),
        source: source(groupOrigins[localName], fallback),
      });
    }
  }
}

/**
 * Adds application and group policies to each operation, so a narrower scope
 * cannot drop one. Applications that declare different policies conflict.
 */
function inheritSettings(
  records: CanonicalRecord[],
  state: AuthorState,
  resolver: RegistryIndex,
): void {
  const applications = [
    ...Object.values(state.applications).flatMap((scoped) =>
      Object.values(scoped),
    ),
    ...Object.values(state.rootApplications),
  ];
  for (const groupName of Object.keys(state.operations)) {
    const pointer = `#/groups/${groupName}`;
    const parents = applications.filter((application) =>
      application.groups.some(
        (group) => resolver.pointer(group, "group") === pointer,
      ),
    );
    const declared = parents
      .filter((app) => app.policies.length > 0)
      .map((application) =>
        sortedRefs(application.policies, "policy", resolver),
      );
    const [shared = [], ...others] = declared;
    if (
      others.some((other) => JSON.stringify(other) !== JSON.stringify(shared))
    ) {
      throw new TypeError(
        `group ${groupName} has conflicting application policy defaults`,
      );
    }
    const inherited = [...shared];
    const groups: AuthorState["groups"][string][] = [];
    const visited = new Set<string>();
    let current: string | undefined = groupName;
    while (current !== undefined && !visited.has(current)) {
      visited.add(current);
      const group: AuthorState["groups"][string] | undefined =
        state.groups[current];
      if (group) groups.push(group);
      inherited.push(...sortedRefs(group?.policies ?? [], "policy", resolver));
      current =
        group?.parent === undefined
          ? undefined
          : resolver.pointer(group.parent, "group").slice("#/groups/".length);
    }
    for (const localName of Object.keys(state.operations[groupName] ?? {})) {
      const name = qualify(groupName, localName);
      const index = records.findIndex(
        (record) => record.kind === "operation" && record.name === name,
      );
      const record = requirePresent(records[index], `operation.${name}`);
      const value = record.value as JsonObject;
      const operation = requirePresent(
        state.operations[groupName]?.[localName],
        name,
      );
      const feature =
        operation.feature === undefined
          ? undefined
          : Object.values(state.features[groupName] ?? {}).find(
              (item) => item.identity === operation.feature?.identity,
            );
      const execution = { ...(value.execution as JsonObject) };
      for (const key of ["timeout", "retry"] as const) {
        if (execution[key] !== undefined) continue;
        let setting =
          feature?.[key] ??
          groups.find((group) => group[key] !== undefined)?.[key];
        if (setting === undefined) {
          for (const app of parents) {
            const candidate = app[key];
            if (candidate === undefined) continue;
            if (
              setting !== undefined &&
              JSON.stringify(setting) !== JSON.stringify(candidate)
            )
              throw new TypeError(
                `operation ${name} has conflicting application ${key} defaults`,
              );
            setting = candidate;
          }
        }
        if (setting === undefined) continue;
        execution[key] =
          "seconds" in setting
            ? { seconds: setting.seconds }
            : {
                max_attempts: setting.maxAttempts,
                ...(setting.backoff === undefined
                  ? {}
                  : { backoff: { seconds: setting.backoff.seconds } }),
              };
      }
      const access = value.access as JsonObject;
      const policies = new Map(
        [...inherited, ...(access.policies as JsonObject[])].map((policy) => [
          JSON.stringify(policy),
          policy,
        ]),
      );
      records[index] = {
        ...record,
        value: {
          ...value,
          execution,
          access: { ...access, policies: [...policies.values()] },
        },
      };
    }
  }
}

export function recordsFromState(
  state: AuthorState,
  sourcePath: string,
): readonly CanonicalRecord[] {
  const resolver = new RegistryIndex(state);
  const fallback: ProtocolSourceLocation = { path: sourcePath };
  const info: Record<string, JsonValue> = {
    title: state.info.title,
    version: state.info.version,
  };
  if (state.info.description !== undefined) {
    info.description = state.info.description;
  }

  const records: CanonicalRecord[] = [
    { kind: "info", value: info, source: source(state.origins.info, fallback) },
  ];

  for (const [name, store] of Object.entries(state.stores).sort(([a], [b]) =>
    a.localeCompare(b),
  )) {
    records.push({
      kind: "store",
      name,
      value: {
        ...(store.execution === undefined
          ? {}
          : { execution: { namespace: store.execution.namespace } }),
        ...(store.namespaceDescriptions === undefined
          ? {}
          : { namespace_descriptions: { ...store.namespaceDescriptions } }),
        ...(store.extensions?.length
          ? { extensions: [...new Set(store.extensions)].sort() }
          : {}),
        ...(store.description === undefined
          ? {}
          : { description: store.description }),
      },
      source: fallback,
    });
  }

  append(
    records,
    "group",
    state.groups,
    state.origins.groups,
    fallback,
    (value) => {
      const result: Record<string, JsonValue> = {
        policies: sortedRefs(value.policies, "policy", resolver),
      };
      if (value.parent !== undefined) {
        result.parent = ref(resolver.pointer(value.parent, "group"));
      }
      if (value.description !== undefined) {
        result.description = value.description;
      }
      const facets = scopeFacets(value.facets);
      if (facets !== undefined) result.facets = facets;
      semanticMetadata(value, result);
      return result;
    },
  );

  appendScoped(
    records,
    "property-primitive",
    state.primitives,
    state.origins.primitives,
    fallback,
    (value) => compilePrimitive(value, resolver),
  );
  appendScoped(
    records,
    "property-enum",
    state.enums,
    state.origins.enums,
    fallback,
    (value) => compileEnum(value, resolver),
  );
  appendScoped(
    records,
    "property-composite",
    state.composites,
    state.origins.composites,
    fallback,
    (value) => compileComposite(value, resolver),
  );
  appendScoped(
    records,
    "property-literal",
    state.literals,
    state.origins.literals,
    fallback,
    (value) => compileLiteral(value, resolver),
  );
  appendScoped(
    records,
    "property-union",
    state.unions,
    state.origins.unions,
    fallback,
    (value) => compileUnion(value, resolver),
  );
  appendScoped(
    records,
    "property-record",
    state.records,
    state.origins.records,
    fallback,
    (value) => compileRecord(value, resolver),
  );
  appendScoped(
    records,
    "property-tuple",
    state.tuples,
    state.origins.tuples,
    fallback,
    (value) => compileTuple(value, resolver),
  );
  appendScoped(
    records,
    "property-generic",
    state.generics,
    state.origins.generics,
    fallback,
    (value) => compileGeneric(value, resolver),
  );
  appendScoped(
    records,
    "property-temporal",
    state.temporal,
    state.origins.temporal,
    fallback,
    (value) => compileTemporal(value, resolver),
  );
  appendScoped(
    records,
    "query",
    state.queries,
    state.origins.queries,
    fallback,
    (value) => compileQuery(value, resolver),
  );
  appendScoped(
    records,
    "schema",
    state.schemas,
    state.origins.schemas,
    fallback,
    (value) => compileSchema(value, resolver),
  );
  appendScoped(
    records,
    "expression",
    state.expressions,
    state.origins.expressions,
    fallback,
    (value) => compileExpression(value, resolver),
  );
  appendScoped(
    records,
    "policy",
    state.policies,
    state.origins.policies,
    fallback,
    (value) => compilePolicy(value, resolver),
  );
  appendScoped(
    records,
    "failure",
    state.failures,
    state.origins.failures,
    fallback,
    (value) => compileFailure(value, resolver),
  );
  appendScoped(
    records,
    "event",
    state.events,
    state.origins.events,
    fallback,
    (value) => compileEvent(value, resolver),
  );
  appendScoped(
    records,
    "operation",
    state.operations,
    state.origins.operations,
    fallback,
    (value) => compileOperation(value, resolver),
  );
  inheritSettings(records, state, resolver);
  appendScoped(
    records,
    "view",
    state.views,
    state.origins.views,
    fallback,
    (value) => compileView(value, resolver),
  );
  appendScoped(
    records,
    "workflow",
    state.workflows,
    state.origins.workflows,
    fallback,
    (value) => compileWorkflow(value, resolver),
  );
  appendScoped(
    records,
    "surface",
    state.surfaces,
    state.origins.surfaces,
    fallback,
    (value) => compileSurface(value, resolver),
  );
  appendScoped(
    records,
    "theme",
    state.themes,
    state.origins.themes,
    fallback,
    (value) => compileTheme(value, resolver),
  );
  appendScoped(
    records,
    "feature",
    state.features,
    state.origins.features,
    fallback,
    (value) => compileFeature(value, resolver),
  );
  appendScoped(
    records,
    "application",
    state.applications,
    state.origins.applications,
    fallback,
    (value) => compileApplication(value, resolver),
  );

  for (const [name, application] of Object.entries(state.rootApplications).sort(
    ([a], [b]) => a.localeCompare(b),
  )) {
    if (
      records.some(
        (record) => record.kind === "application" && record.name === name,
      )
    )
      throw new TypeError(`duplicate application identity: ${name}`);
    records.push({
      kind: "application",
      name,
      value: compileApplication(application, resolver),
      source: source(application.origin, fallback),
    });
  }

  return records;
}
