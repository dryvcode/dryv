import type {
  AuthorState,
  DeclarationKind,
  DeclarationRef,
  OperationPortRefState,
  ProjectionFieldState,
  ProjectionPurposeState,
  ProjectionState,
  QueryOperatorState,
  QueryState,
  PropertyDeclarationKind,
  SchemaFieldState,
  SchemaState,
  SchemaStorageIndexState,
  ValueTargetKind,
  ValueTargetState,
  WorkflowPortRefState,
  WorkflowStepRefState,
} from "@dryvcode/author";
import { CompilerError, ErrorCode, requirePresent } from "#/errors";
import { qualify } from "#/mapping/naming";

interface RegisteredIdentity {
  readonly kind: DeclarationKind;
  readonly name: string;
}

interface FieldQueryCapabilities {
  readonly operators: readonly QueryOperatorState[];
  readonly sortable: boolean;
  readonly searchable: boolean;
  readonly nested: boolean;
}

interface EffectiveStorageRules {
  readonly hasRules: boolean;
  readonly primaryKey?: readonly string[];
  readonly indexes: readonly SchemaStorageIndexState[];
  readonly concreteStored: boolean;
}

interface PortCounts {
  readonly inputs: number;
  readonly outputs: number;
}

/** An operation's input shape, for checking named port refs. */
interface OperationPorts {
  readonly fields: readonly string[] | undefined;
  readonly schema: DeclarationRef<"schema"> | undefined;
  readonly output: boolean;
}

const scopedRegistryKinds = {
  primitives: "primitive",
  enums: "enum",
  composites: "composite",
  literals: "literal",
  unions: "union",
  records: "record",
  tuples: "tuple",
  generics: "generic",
  temporal: "temporal",
  schemas: "schema",
  queries: "query",
  expressions: "expression",
  policies: "policy",
  failures: "failure",
  events: "event",
  operations: "operation",
  views: "view",
  workflows: "workflow",
  surfaces: "surface",
  themes: "theme",
  features: "feature",
  applications: "application",
} as const satisfies Readonly<Record<string, DeclarationKind>>;

type ScopedRegistryName = keyof typeof scopedRegistryKinds;

const baseQueryOperators = ["equal", "notEqual", "in", "notIn"] as const;
const stringQueryOperators = [
  ...baseQueryOperators,
  "contains",
  "startsWith",
  "endsWith",
] as const;
const numberQueryOperators = [
  ...baseQueryOperators,
  "greaterThan",
  "greaterThanOrEqual",
  "lessThan",
  "lessThanOrEqual",
  "between",
] as const;
const temporalQueryOperators = [
  ...baseQueryOperators,
  "before",
  "after",
  "between",
] as const;
const nullableQueryOperators = ["isNull", "isNotNull"] as const;
const optionalQueryOperators = ["exists", "notExists"] as const;
const arrayQueryOperators = [
  "contains",
  "containsAny",
  "containsAll",
  "isEmpty",
  "isNotEmpty",
] as const;

function token(value: string): string {
  return value.replaceAll("~", "~0").replaceAll("/", "~1");
}

function sameIndexSignature(
  left: SchemaStorageIndexState,
  right: SchemaStorageIndexState,
): boolean {
  return (
    left.unique === right.unique &&
    (left.method ?? "btree") === (right.method ?? "btree") &&
    left.where?.identity === right.where?.identity &&
    left.fields.length === right.fields.length &&
    left.fields.every((field, position) => field === right.fields[position])
  );
}

export class RegistryIndex {
  readonly #identities = new Map<symbol, RegisteredIdentity>();
  readonly #genericArities = new Map<symbol, number>();
  readonly #operationPorts = new Map<symbol, OperationPorts>();
  readonly #workflowPorts = new Map<symbol, PortCounts>();
  readonly #workflowSteps = new Map<symbol, ReadonlySet<string>>();
  readonly #fieldQueryCapabilities = new Map<symbol, FieldQueryCapabilities>();
  readonly #queries = new Map<symbol, QueryState>();
  readonly #schemas = new Map<symbol, SchemaState>();

  constructor(state: AuthorState) {
    for (const [name, app] of Object.entries(state.rootApplications)) {
      this.#register(app.identity, app.kind, "application", name);
    }

    for (const name of Object.keys(state.groups).sort()) {
      const declaration = requirePresent(state.groups[name], `groups.${name}`);
      this.#register(declaration.identity, declaration.kind, "group", name);
    }

    for (const registry of Object.keys(
      scopedRegistryKinds,
    ) as ScopedRegistryName[]) {
      const expected = scopedRegistryKinds[registry];
      const scopes = state[registry] as Readonly<
        Record<
          string,
          Readonly<
            Record<
              string,
              { readonly identity: symbol; readonly kind: DeclarationKind }
            >
          >
        >
      >;
      for (const groupName of Object.keys(scopes).sort()) {
        if (state.groups[groupName] === undefined) {
          throw new CompilerError(
            ErrorCode.REPRESENTATION_INVALID,
            `${registry} scope ${groupName} does not name a composed group`,
          );
        }
        const groupScopes = requirePresent(
          scopes[groupName],
          `${registry}.${groupName}`,
        );
        for (const localName of Object.keys(groupScopes).sort()) {
          const declaration = requirePresent(
            groupScopes[localName],
            `${registry}.${groupName}.${localName}`,
          );
          this.#register(
            declaration.identity,
            declaration.kind,
            expected,
            qualify(groupName, localName),
          );
        }
      }
    }

    for (const groupName of Object.keys(state.generics).sort()) {
      for (const generic of Object.values(
        requirePresent(state.generics[groupName], `generics.${groupName}`),
      )) {
        if (generic.genericKind === "definition") {
          this.#genericArities.set(generic.identity, generic.parameters.length);
        }
      }
    }

    for (const groupName of Object.keys(state.operations).sort()) {
      for (const operation of Object.values(
        requirePresent(state.operations[groupName], `operations.${groupName}`),
      )) {
        const input = operation.input;
        this.#operationPorts.set(operation.identity, {
          fields:
            input?.kind === "fields"
              ? input.fields.map((item) => item.name)
              : undefined,
          schema: input?.kind === "schema" ? input.schema : undefined,
          output: operation.output !== undefined,
        });
      }
    }

    for (const groupName of Object.keys(state.workflows).sort()) {
      for (const workflow of Object.values(
        requirePresent(state.workflows[groupName], `workflows.${groupName}`),
      )) {
        this.#workflowPorts.set(workflow.identity, {
          inputs: workflow.inputs.length,
          outputs: workflow.outputs.length,
        });
        this.#workflowSteps.set(
          workflow.identity,
          new Set(Object.keys(workflow.steps)),
        );
      }
    }

    for (const groupName of Object.keys(state.primitives).sort()) {
      for (const property of Object.values(
        requirePresent(state.primitives[groupName], `primitives.${groupName}`),
      )) {
        this.#fieldQueryCapabilities.set(
          property.identity,
          property.type === "string"
            ? {
                operators: stringQueryOperators,
                sortable: true,
                searchable: true,
                nested: false,
              }
            : property.type === "number"
              ? {
                  operators: numberQueryOperators,
                  sortable: true,
                  searchable: false,
                  nested: false,
                }
              : {
                  operators: baseQueryOperators,
                  sortable: true,
                  searchable: false,
                  nested: false,
                },
        );
      }
    }

    for (const groupName of Object.keys(state.temporal).sort()) {
      for (const property of Object.values(
        requirePresent(state.temporal[groupName], `temporal.${groupName}`),
      )) {
        this.#fieldQueryCapabilities.set(property.identity, {
          operators: temporalQueryOperators,
          sortable: true,
          searchable: false,
          nested: false,
        });
      }
    }

    for (const groupName of Object.keys(state.enums).sort()) {
      for (const property of Object.values(
        requirePresent(state.enums[groupName], `enums.${groupName}`),
      )) {
        this.#fieldQueryCapabilities.set(property.identity, {
          operators: property.ordered
            ? temporalQueryOperators
            : baseQueryOperators,
          sortable: property.ordered,
          searchable: false,
          nested: false,
        });
      }
    }

    for (const groupName of Object.keys(state.literals).sort()) {
      for (const property of Object.values(
        requirePresent(state.literals[groupName], `literals.${groupName}`),
      )) {
        this.#fieldQueryCapabilities.set(property.identity, {
          operators: ["equal", "notEqual"],
          sortable: false,
          searchable: false,
          nested: false,
        });
      }
    }

    for (const groupName of Object.keys(state.composites).sort()) {
      for (const property of Object.values(
        requirePresent(state.composites[groupName], `composites.${groupName}`),
      )) {
        this.#fieldQueryCapabilities.set(property.identity, {
          operators: [],
          sortable: false,
          searchable: false,
          nested: true,
        });
      }
    }

    for (const group of Object.values(state.queries)) {
      for (const query of Object.values(group))
        this.#queries.set(query.identity, query);
    }

    for (const groupName of Object.keys(state.schemas).sort()) {
      for (const schema of Object.values(
        requirePresent(state.schemas[groupName], `schemas.${groupName}`),
      )) {
        this.#schemas.set(schema.identity, schema);
        this.#fieldQueryCapabilities.set(schema.identity, {
          operators: [],
          sortable: false,
          searchable: false,
          nested: true,
        });
      }
    }

    for (const schema of this.#schemas.values()) {
      this.#effectiveStorageRules({
        kind: "schema",
        identity: schema.identity,
      });
    }
  }

  #register(
    identity: symbol,
    actual: DeclarationKind,
    expected: DeclarationKind,
    name: string,
  ): void {
    if (actual !== expected) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `${name} has kind ${actual}; expected ${expected}`,
      );
    }
    const prior = this.#identities.get(identity);
    if (prior !== undefined) {
      throw new CompilerError(
        ErrorCode.REGISTRATION_DUPLICATE,
        `declaration registered as both ${prior.kind} ${prior.name} and ${actual} ${name}`,
      );
    }
    this.#identities.set(identity, { kind: actual, name });
  }

  resolve(ref: DeclarationRef, expected: DeclarationKind): string {
    if (ref === undefined || ref === null)
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `missing ${expected} declaration reference; use matching Author and Compiler builds`,
      );
    const found = this.#identities.get(ref.identity);
    if (found === undefined) {
      const named =
        ref.label === undefined
          ? ""
          : ` ${ref.label}; list its group in the application's groups`;
      throw new CompilerError(
        ErrorCode.REFERENCE_UNREGISTERED,
        `unregistered ${ref.kind} declaration reference${named}`,
      );
    }
    if (found.kind !== expected || ref.kind !== expected) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `reference expected ${expected}, resolved ${found.kind} ${found.name}`,
      );
    }
    return found.name;
  }

  #schema(ref: DeclarationRef<"schema">): SchemaState {
    const name = this.resolve(ref, "schema");
    const schema = this.#schemas.get(ref.identity);
    if (schema === undefined) {
      throw new CompilerError(
        ErrorCode.REFERENCE_UNREGISTERED,
        `registered schema ${name} is missing from the Author representation`,
      );
    }
    return schema;
  }

  queryDefinition(ref: DeclarationRef<"query">): QueryState {
    return requirePresent(this.#queries.get(ref.identity), "query declaration");
  }

  queryParameters(
    query: QueryState,
  ): import("@dryvcode/author").ReadQueryState["parameters"] {
    if ("transaction" in query) return {};
    if (!query.inputSchema) return query.parameters;
    const parameters: Record<
      string,
      {
        value: DeclarationRef<PropertyDeclarationKind>;
        optional: boolean;
        array?: true;
      }
    > = {};
    for (const [name, field] of Object.entries(
      this.effectiveSchemaFields(query.inputSchema),
    )) {
      const target = field.target;
      if (
        !("identity" in target) ||
        target.kind === "schema" ||
        field.nullable
      ) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `query input field ${name} must reference a non-null scalar property`,
        );
      }
      parameters[name] = {
        value: { identity: target.identity, kind: target.kind },
        optional: field.optional === true,
        ...(field.array ? { array: true as const } : {}),
      };
    }
    for (const [name, item] of Object.entries(query.parameters)) {
      if (parameters[name] !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `query parameter ${name} is also a field of the input schema`,
        );
      }
      parameters[name] = item;
    }
    return parameters;
  }

  effectiveSchemaFields(
    ref: DeclarationRef<"schema">,
    active: ReadonlySet<symbol> = new Set(),
  ): Readonly<Record<string, SchemaFieldState>> {
    const name = this.resolve(ref, "schema");
    if (active.has(ref.identity)) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `schema inheritance cycle detected at ${name}`,
      );
    }
    const schema = this.#schema(ref);
    const nextActive = new Set(active);
    nextActive.add(ref.identity);
    const result: Record<string, SchemaFieldState> = {};

    if (schema.extends !== undefined) {
      const parent = this.#schema(schema.extends);
      if (parent.projection !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `schema ${name} cannot extend projected schema ${this.resolve(schema.extends, "schema")}`,
        );
      }
      Object.assign(
        result,
        this.effectiveSchemaFields(schema.extends, nextActive),
      );
    }

    if (schema.projection !== undefined) {
      if (schema.extends !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `projected schema ${name} cannot extend another schema`,
        );
      }
      const sourceFields = this.effectiveSchemaFields(schema.projection.source);
      for (const [output, projected] of Object.entries(
        this.projectionFields(schema.projection),
      )) {
        const sourceField = requirePresent(
          sourceFields[projected.from],
          `projection source field ${projected.from}`,
        );
        const {
          optional: sourceOptional,
          nullable: sourceNullable,
          array: sourceArray,
          ...rest
        } = sourceField;
        result[output] = {
          ...rest,
          ...(projected.optional === undefined
            ? sourceOptional === true
              ? { optional: true }
              : {}
            : projected.optional
              ? { optional: true }
              : {}),
          ...(projected.nullable === undefined
            ? sourceNullable === true
              ? { nullable: true }
              : {}
            : projected.nullable
              ? { nullable: true }
              : {}),
          ...(projected.array === undefined
            ? sourceArray === undefined
              ? {}
              : { array: { ...sourceArray } }
            : projected.array === false
              ? {}
              : { array: { ...projected.array } }),
        };
      }
    }

    for (const field of Object.keys(schema.fields).sort()) {
      if (result[field] !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `schema ${name} redefines effective field ${field}`,
        );
      }
      result[field] = requirePresent(
        schema.fields[field],
        `schema field ${field}`,
      );
    }
    return result;
  }

  effectiveSchemaFieldNames(
    ref: DeclarationRef<"schema">,
    active: ReadonlySet<symbol> = new Set(),
  ): readonly string[] {
    return Object.keys(this.effectiveSchemaFields(ref, active)).sort();
  }

  #projectionPolicies(projection: ProjectionState): ReadonlySet<symbol> {
    const policies = new Set<symbol>();
    for (const policy of projection.policies ?? []) {
      this.resolve(policy, "policy");
      policies.add(policy.identity);
    }
    return policies;
  }

  #projectionEligible(
    field: SchemaFieldState,
    purpose: ProjectionPurposeState,
    policies: ReadonlySet<symbol>,
  ): boolean {
    if (purpose === "custom") return true;
    if (field.sensitive === true) return false;
    const requiredPolicy =
      purpose === "read" || purpose === "find"
        ? field.policy?.read
        : field.policy?.write;
    if (
      requiredPolicy !== undefined &&
      !policies.has(requiredPolicy.identity)
    ) {
      return false;
    }
    switch (purpose) {
      case "read":
        return true;
      case "create":
        return (
          field.generated === undefined &&
          field.mutation !== "system" &&
          field.mutation !== "context" &&
          field.mutation !== "transition" &&
          field.related === undefined
        );
      case "edit":
        return field.mutation === undefined && field.related === undefined;
      case "find":
        return field.find !== undefined;
    }
  }

  projectionFields(
    projection: ProjectionState,
  ): Readonly<Record<string, ProjectionFieldState>> {
    const sourceName = this.resolve(projection.source, "schema");
    const source = this.#schema(projection.source);
    if (source.projection !== undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `projection source ${sourceName} is itself a projection`,
      );
    }
    if (source.abstract === true) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `projection source ${sourceName} cannot be abstract`,
      );
    }

    const sourceFields = this.effectiveSchemaFields(projection.source);
    const policies = this.#projectionPolicies(projection);
    const eligible = new Set(
      Object.keys(sourceFields).filter((field) =>
        this.#projectionEligible(
          requirePresent(sourceFields[field], `source field ${field}`),
          projection.purpose,
          policies,
        ),
      ),
    );
    const { pick, omit, rename = {}, usage = {} } = projection.selection;
    if (projection.purpose === "custom" && pick === undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "custom projection requires an explicit non-empty pick selection",
      );
    }
    if (pick !== undefined && omit !== undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        "projection cannot combine pick and omit selectors",
      );
    }

    const selected = new Set<string>();
    if (pick !== undefined) {
      for (const field of pick) {
        if (sourceFields[field] === undefined) {
          throw new CompilerError(
            ErrorCode.REPRESENTATION_INVALID,
            `projection selects unknown source field ${sourceName}.${field}`,
          );
        }
        if (!eligible.has(field)) {
          throw new CompilerError(
            ErrorCode.REPRESENTATION_INVALID,
            `projection purpose ${projection.purpose} cannot select source field ${sourceName}.${field}`,
          );
        }
        selected.add(field);
      }
    } else {
      for (const field of eligible) selected.add(field);
      for (const field of omit ?? []) {
        if (sourceFields[field] === undefined || !eligible.has(field)) {
          throw new CompilerError(
            ErrorCode.REPRESENTATION_INVALID,
            `projection cannot omit unavailable source field ${sourceName}.${field}`,
          );
        }
        selected.delete(field);
      }
    }

    if (selected.size === 0) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `projection from ${sourceName} must resolve at least one field`,
      );
    }
    for (const field of Object.keys(rename)) {
      if (!selected.has(field)) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `projection rename references unselected source field ${sourceName}.${field}`,
        );
      }
    }
    for (const field of Object.keys(usage)) {
      if (!selected.has(field)) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `projection usage references unselected source field ${sourceName}.${field}`,
        );
      }
    }

    const result: Record<string, ProjectionFieldState> = {};
    for (const sourceField of selected) {
      const outputField = rename[sourceField] ?? sourceField;
      if (!outputField.trim() || result[outputField] !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `invalid or duplicate projection output field ${outputField}`,
        );
      }
      const amendment = usage[sourceField];
      result[outputField] = {
        from: sourceField,
        ...(amendment?.optional === undefined
          ? {}
          : { optional: amendment.optional }),
        ...(amendment?.nullable === undefined
          ? {}
          : { nullable: amendment.nullable }),
        ...(amendment?.array === undefined
          ? {}
          : {
              array: amendment.array === false ? false : { ...amendment.array },
            }),
      };
    }
    return result;
  }

  #effectiveStorageRules(
    ref: DeclarationRef<"schema">,
    active: ReadonlySet<symbol> = new Set(),
  ): EffectiveStorageRules {
    const name = this.resolve(ref, "schema");
    if (active.has(ref.identity)) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `schema inheritance cycle detected at ${name}`,
      );
    }
    const schema = this.#schema(ref);
    const nextActive = new Set(active);
    nextActive.add(ref.identity);
    let inherited: EffectiveStorageRules = {
      hasRules: false,
      indexes: [],
      concreteStored: false,
    };

    if (schema.extends !== undefined) {
      inherited = this.#effectiveStorageRules(schema.extends, nextActive);
      if (inherited.concreteStored) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `schema ${name} cannot extend concrete stored schema ${this.resolve(schema.extends, "schema")}`,
        );
      }
    }

    const local = schema.facets?.storage;
    if (local !== undefined) {
      if (schema.abstract === true && local.name !== undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `abstract schema ${name} cannot declare concrete storage name ${local.name}`,
        );
      }
      if (schema.abstract !== true && local.name === undefined) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `concrete schema ${name} using storage requires a local storage name`,
        );
      }
    }
    if (
      schema.abstract !== true &&
      inherited.hasRules &&
      local?.name === undefined
    ) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `concrete schema ${name} inherits storage rules and must declare its own storage name`,
      );
    }
    if (inherited.primaryKey !== undefined && local?.primaryKey !== undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `schema ${name} cannot redefine inherited storage primary key`,
      );
    }

    const effectiveFields = new Set(this.effectiveSchemaFieldNames(ref));
    for (const field of local?.primaryKey ?? []) {
      if (!effectiveFields.has(field)) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `storage primary key on ${name} references unknown effective field ${field}`,
        );
      }
    }

    const indexes = [...inherited.indexes];
    const names = new Set(
      inherited.indexes
        .map((index) => index.name)
        .filter((value): value is string => value !== undefined),
    );
    const signatures = [...inherited.indexes];
    for (const index of local?.indexes ?? []) {
      for (const field of index.fields) {
        if (!effectiveFields.has(field)) {
          throw new CompilerError(
            ErrorCode.REPRESENTATION_INVALID,
            `storage index on ${name} references unknown effective field ${field}`,
          );
        }
      }
      if (index.name !== undefined && names.has(index.name)) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `storage index name ${index.name} on ${name} conflicts with an inherited index`,
        );
      }
      if (
        signatures.some((inheritedIndex) =>
          sameIndexSignature(inheritedIndex, index),
        )
      ) {
        throw new CompilerError(
          ErrorCode.REPRESENTATION_INVALID,
          `storage index on ${name} duplicates an inherited index signature`,
        );
      }
      if (index.name !== undefined) names.add(index.name);
      signatures.push(index);
      indexes.push(index);
    }

    const primaryKey = inherited.primaryKey ?? local?.primaryKey;
    return {
      hasRules: inherited.hasRules || local !== undefined,
      ...(primaryKey === undefined ? {} : { primaryKey }),
      indexes,
      concreteStored: schema.abstract !== true && local?.name !== undefined,
    };
  }

  assertGenericApplication(
    ref: DeclarationRef<"generic">,
    argumentCount: number,
  ): void {
    const name = this.resolve(ref, "generic");
    const arity = this.#genericArities.get(ref.identity);
    if (arity === undefined) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `generic application target ${name} is not a generic definition`,
      );
    }
    if (argumentCount !== arity) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `generic application ${name} expected ${arity} argument(s), received ${argumentCount}`,
      );
    }
  }

  assertOperationPort(ref: OperationPortRefState): void {
    const name = this.resolve(ref.operation, "operation");
    const ports = this.#operationPorts.get(ref.operation.identity);
    const fail = (message: string): never => {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `operation ${name}: ${message}`,
      );
    };
    if (ref.direction === "output") {
      if (!ports?.output) fail("has no output");
      return;
    }
    if (ports?.fields === undefined && ports?.schema === undefined)
      fail("has no input");
    if (ref.field === undefined) {
      if (ports?.schema === undefined) {
        fail("only a schema input can be referenced whole; name a field");
      }
      return;
    }
    const names =
      ports?.fields ??
      (ports?.schema === undefined
        ? []
        : this.effectiveSchemaFieldNames(ports.schema));
    if (!names.includes(ref.field)) fail(`input has no field ${ref.field}`);
  }

  assertWorkflowPort(ref: WorkflowPortRefState): void {
    const name = this.resolve(ref.workflow, "workflow");
    const counts = this.#workflowPorts.get(ref.workflow.identity);
    const size = ref.direction === "input" ? counts?.inputs : counts?.outputs;
    if (size === undefined || ref.index < 0 || ref.index >= size) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `workflow port ${name} ${ref.direction}[${ref.index}] does not exist`,
      );
    }
  }

  assertWorkflowStep(ref: WorkflowStepRefState): void {
    const name = this.resolve(ref.workflow, "workflow");
    if (!this.#workflowSteps.get(ref.workflow.identity)?.has(ref.step)) {
      throw new CompilerError(
        ErrorCode.REPRESENTATION_INVALID,
        `workflow step ${name}.${ref.step} does not exist`,
      );
    }
  }

  fieldQueryCapabilities(
    target: ValueTargetState,
    usage: {
      readonly optional?: true;
      readonly nullable?: true;
      readonly array?: Readonly<Record<string, unknown>>;
    },
  ): FieldQueryCapabilities {
    const base =
      "identity" in target
        ? (this.#fieldQueryCapabilities.get(target.identity) ?? {
            operators: [],
            sortable: false,
            searchable: false,
            nested: false,
          })
        : {
            operators: [],
            sortable: false,
            searchable: false,
            nested: false,
          };
    const operators = new Set<QueryOperatorState>(base.operators);
    if (usage.nullable === true) {
      nullableQueryOperators.forEach((operator) => {
        operators.add(operator);
      });
    }
    if (usage.optional === true) {
      optionalQueryOperators.forEach((operator) => {
        operators.add(operator);
      });
    }
    if (usage.array !== undefined) {
      arrayQueryOperators.forEach((operator) => {
        operators.add(operator);
      });
    }
    return {
      operators: [...operators].sort(),
      sortable: base.sortable,
      searchable: base.searchable,
      nested: base.nested,
    };
  }

  pointer(ref: DeclarationRef, expected: DeclarationKind): string {
    const name = token(this.resolve(ref, expected));
    const roots: Readonly<Record<DeclarationKind, string>> = {
      group: "#/groups/",
      schema: "#/schemas/",
      query: "#/queries/",
      expression: "#/expressions/",
      policy: "#/policies/",
      failure: "#/failures/",
      event: "#/events/",
      operation: "#/operations/",
      view: "#/views/",
      workflow: "#/workflows/",
      surface: "#/surfaces/",
      theme: "#/themes/",
      feature: "#/features/",
      application: "#/applications/",
      primitive: "#/properties/primitives/",
      enum: "#/properties/enums/",
      composite: "#/properties/composites/",
      literal: "#/properties/literals/",
      union: "#/properties/unions/",
      record: "#/properties/records/",
      tuple: "#/properties/tuples/",
      generic: "#/properties/generics/",
      temporal: "#/properties/temporal/",
    };
    return `${roots[expected]}${name}`;
  }

  valuePointer(ref: DeclarationRef<ValueTargetKind>): string {
    return this.pointer(ref, ref.kind);
  }
}
