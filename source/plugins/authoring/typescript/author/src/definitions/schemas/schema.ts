import type { SchemaRoleState } from "#/contracts/index";
import type { FailureRef, PolicyRef } from "#/foundation/ref";
import type {
  DeclarationRef,
  CanonicalValue,
  ExplanationKindState,
  ExplanationState,
  SchemaFieldState,
  SchemaInvariantState,
  SchemaState,
  StorageViewState,
} from "#/contracts/index";
import { definitionMetadata } from "#/definitions/properties/metadata";
import type {
  InferSchemaField,
  InferSchemaFields,
  SchemaFieldMap,
  SchemaFieldLike,
} from "#/definitions/schemas/field";
import type {
  ProjectionDeclaration,
  ProjectionOutputFields,
  ProjectionSelectionMap,
} from "#/definitions/schemas/projection";
import type { StorageFacet } from "#/data/storage";
import { Declaration } from "#/foundation/declaration";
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
import {
  fieldOperands,
  type FieldOperands,
  type Operand,
} from "#/definitions/expressions/builder";
import type { ExpressionDeclaration } from "#/definitions/expressions/expression";
import type { GroupDeclaration } from "#/foundation/group";
import { SchemaFieldRef, SchemaRef } from "#/foundation/ref";
import type {
  ExpressionRef,
  InferRefField,
  QueryRef,
  RefFieldMap,
} from "#/foundation/ref";

export interface StorageViewInput {
  readonly lifecycle?: "migrations" | "objects";
  readonly query: { ref(): StorageViewState["query"] };
  readonly namespace?: string;
  readonly materialized?: boolean;
}

export interface SchemaFacetsInput<K extends string = string> {
  readonly storage?: StorageFacet<K>;
}

export class SchemaDeclaration<
  TLocal extends SchemaFieldMap = SchemaFieldMap,
  TEffective extends SchemaFieldMap = TLocal,
> extends Declaration<"schema"> {
  declare readonly __fields?: TEffective;
  declare readonly __value?: InferSchemaFields<TEffective>;
  private _fields: SchemaFieldMap;
  private _description?: string;
  private _role?: SchemaRoleState;
  private _abstract = false;
  private _owner: NonNullable<SchemaState["owner"]>[number][] = [];
  private _unique: NonNullable<SchemaState["unique"]>[number][] = [];
  private _softDelete?: string;
  private _unknownProperties?: "reject" | "strip" | "keep";
  private _extends?: SchemaRef<SchemaFieldMap>;
  private _projection?: ProjectionDeclaration<
    RefFieldMap,
    ProjectionSelectionMap
  >;
  private _examples: CanonicalValue[] = [];
  private _views: Record<string, StorageViewState> = {};
  private _fromQuery?: SchemaState["fromQuery"];
  private _invariants: SchemaInvariantState[] = [];
  private _facets?: SchemaFacetsInput<string>;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  constructor(fieldsValue: TLocal, fromQuery?: SchemaState["fromQuery"]) {
    super("schema");
    this._fields = { ...fieldsValue };
    if (fromQuery !== undefined) this._fromQuery = fromQuery;
  }

  /** Use a named, registered schema in projections, fields and operation ports. */
  asRef(): SchemaRef<TEffective> {
    if (this._group === undefined) {
      throw new TypeError(
        "Schema must be registered on a Group before calling asRef()",
      );
    }
    return new SchemaRef(this.identity);
  }

  /**
   * Create a field handle from this declaration's stable identity. This allows
   * relations to refer to schema declarations before their Group registration.
   */
  field<K extends Extract<keyof TEffective, string>>(
    name: K,
  ): SchemaFieldRef<InferSchemaField<TEffective[K]>> {
    return new SchemaFieldRef(this.ref(), name);
  }

  /**
   * Author a boolean rule over this schema's fields (including inherited ones):
   * `Unit.check((v) => v.scale.gt(0))`. Register the result in a group's `expressions(...)` and
   * attach it with `.invariant(...)`, or use it as a policy rule. `contextName` is the context the
   * rule reads from (`"value"` for invariants; a policy's required name for policies).
   */
  check(
    build: (fields: FieldOperands<TEffective>) => Operand,
    contextName = "value",
  ): ExpressionDeclaration<boolean> {
    return build(fieldOperands<TEffective>(contextName))
      .expr as ExpressionDeclaration<boolean>;
  }

  /**
   * One-step invariant: author the rule, register it as an expression in the owning Group under
   * `name` and attach it to this schema:
   * `reference.schema("Value", ...).rule("NotSelfSuperseding", (v) => v.id.ne(v.supersedes_id))`.
   * A Group may be passed first when the schema was not created through `group.schema(...)`.
   */
  rule(
    name: string,
    build: (fields: FieldOperands<TEffective>) => Operand,
    options?: { readonly message?: string },
  ): this;
  rule(
    group: GroupDeclaration,
    name: string,
    build: (fields: FieldOperands<TEffective>) => Operand,
    options?: { readonly message?: string },
  ): this;
  rule(
    first: string | GroupDeclaration,
    second: unknown,
    third?: unknown,
    fourth?: unknown,
  ): this {
    const explicit = typeof first !== "string";
    const group = explicit ? first : this._group;
    if (group === undefined) {
      throw new TypeError(
        "rule needs a Group: create the schema with group.schema(...) or pass the Group first",
      );
    }
    const name = (explicit ? second : first) as string;
    const build = (explicit ? third : second) as (
      fields: FieldOperands<TEffective>,
    ) => Operand;
    const options = ((explicit ? fourth : third) ?? {}) as {
      readonly message?: string;
    };
    // The rule is registered per schema ("<Schema><Rule>") so the same rule name can be used by
    // several schemas of one Group.
    const owner = group._registeredName(this) ?? "";
    const ref = group.expression(`${owner}${name}`, this.check(build));
    return this.invariant(name, ref, options);
  }

  description(value: string): this {
    this._description = requireText(value, "schema description");
    return this;
  }

  role(value: SchemaRoleState): this {
    this._role = value;
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "schema tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "schema explanation"));
    return this;
  }

  /**
   * Who a record belongs to: its field and the policy value that must match, or
   * only the field when it is a relation to an owned schema. Called twice, it
   * declares alternative owners of which each record has exactly one.
   */
  ownedBy(field: string, value?: { policy: PolicyRef; name: string }): this {
    this._owner.push(
      value === undefined
        ? { field }
        : { field, policy: value.policy.ref(), name: value.name },
    );
    return this;
  }

  /** No two records share these fields; `when` limits the rule to records it covers. */
  unique(
    fields: readonly string[],
    rule: {
      readonly failure: FailureRef;
      readonly when?: DeclarationRef<"expression">;
    },
  ): this {
    this._unique.push({
      fields: [...fields],
      failure: rule.failure.ref(),
      ...(rule.when === undefined ? {} : { when: rule.when }),
    });
    return this;
  }

  /** The nullable instant that marks a record deleted; declare it once on a base. */
  softDelete(field: string): this {
    this._softDelete = field;
    return this;
  }

  /** What to do with undeclared properties wherever this schema is the input. */
  unknownProperties(policy: "reject" | "strip" | "keep"): this {
    this._unknownProperties = policy;
    return this;
  }

  abstract(value = true): this {
    this._abstract = value;
    return this;
  }

  /** Inherit from a registered schema ref or from a schema created with `group.schema(...)`. */
  extends<TParentEffective extends SchemaFieldMap>(
    value:
      | SchemaRef<TParentEffective>
      | SchemaDeclaration<SchemaFieldMap, TParentEffective>,
  ): SchemaDeclaration<TLocal, TEffective & TParentEffective> {
    this._extends = value as unknown as SchemaRef<SchemaFieldMap>;
    return this as unknown as SchemaDeclaration<
      TLocal,
      TEffective & TParentEffective
    >;
  }

  projection<
    TSourceFields extends RefFieldMap,
    TSelection extends ProjectionSelectionMap,
  >(
    value: ProjectionDeclaration<TSourceFields, TSelection>,
  ): SchemaDeclaration<
    TLocal,
    TEffective & ProjectionOutputFields<TSelection>
  > {
    this._projection = value as unknown as ProjectionDeclaration<
      RefFieldMap,
      ProjectionSelectionMap
    >;
    return this as unknown as SchemaDeclaration<
      TLocal,
      TEffective & ProjectionOutputFields<TSelection>
    >;
  }

  /** Declare named database views from read queries rooted in this schema. */
  views(values: Readonly<Record<string, StorageViewInput>>): this {
    for (const [name, view] of Object.entries(values)) {
      if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(name))
        throw new TypeError(
          "schema view names use letters, digits and underscores and start with a letter",
        );
      if (Object.hasOwn(this._views, name))
        throw new TypeError(`duplicate schema view ${name}`);
      this._views[name] = {
        query: view.query.ref(),
        ...(view.lifecycle === undefined ? {} : { lifecycle: view.lifecycle }),
        ...(view.namespace === undefined ? {} : { namespace: view.namespace }),
        ...(view.materialized ? { materialized: true } : {}),
      };
    }
    return this;
  }

  facets(value: SchemaFacetsInput<Extract<keyof TEffective, string>>): this {
    if (value.storage === undefined) {
      throw new TypeError("schema facets requires at least one semantic facet");
    }
    this._facets = value as SchemaFacetsInput<string>;
    return this;
  }

  /**
   * A rule every valid value satisfies. Read this schema's fields with
   * `expression.context("value", "fieldName")`.
   */
  invariant(
    name: string,
    rule: ExpressionRef<boolean>,
    options: { readonly message?: string; readonly description?: string } = {},
  ): this {
    const invariantName = requireText(name, "invariant name");
    if (!/^[A-Za-z][A-Za-z0-9]*$/.test(invariantName)) {
      throw new TypeError(
        `invariant name ${JSON.stringify(invariantName)} must be alphanumeric and start with a letter`,
      );
    }
    if (this._invariants.some((item) => item.name === invariantName)) {
      throw new TypeError(
        `duplicate invariant ${JSON.stringify(invariantName)}`,
      );
    }
    this._invariants.push({
      name: invariantName,
      ...(options.description === undefined
        ? {}
        : {
            description: requireText(
              options.description,
              "invariant description",
            ),
          }),
      rule: rule.ref(),
      ...(options.message === undefined
        ? {}
        : { message: requireText(options.message, "invariant message") }),
    });
    return this;
  }

  examples(values: readonly CanonicalValue[]): this {
    this._examples = [...values];
    return this;
  }

  add<const T extends SchemaFieldMap>(
    values: T,
  ): SchemaDeclaration<TLocal & T, TEffective & T> {
    this._fields = { ...this._fields, ...values };
    return this as unknown as SchemaDeclaration<TLocal & T, TEffective & T>;
  }

  override toState(): SchemaState {
    const projection = this._projection?.toState();
    const storage = this._facets?.storage?.toState();

    if (projection !== undefined) {
      if (this._abstract) {
        throw new TypeError("projected schemas cannot be abstract");
      }
      if (this._extends !== undefined) {
        throw new TypeError("projected schemas cannot extend another schema");
      }
      if (storage !== undefined) {
        throw new TypeError("projected schemas cannot define storage facets");
      }
    }

    if (storage !== undefined) {
      if (this._abstract && storage.name !== undefined) {
        throw new TypeError(
          "abstract schemas may define inherited storage rules but cannot have a concrete storage name",
        );
      }
      if (!this._abstract && storage.name === undefined) {
        throw new TypeError(
          "concrete schemas using the storage facet require a storage name",
        );
      }
    }

    const mapped: Record<string, SchemaFieldState> = {};
    for (const key of Object.keys(this._fields)) {
      mapped[key] = requirePresent(
        this._fields[key],
        `schema field ${key}`,
      ).toState(this.ref());
    }

    return {
      identity: this.identity,
      kind: "schema",
      ...(this._role === undefined ? {} : { role: this._role }),
      fields: mapped,
      ...(this._abstract ? { abstract: true } : {}),
      ...(this._extends === undefined ? {} : { extends: this._extends.ref() }),
      ...(this._owner.length ? { owner: this._owner } : {}),
      ...(this._unique.length ? { unique: this._unique } : {}),
      ...(this._softDelete === undefined
        ? {}
        : { softDelete: this._softDelete }),
      ...(this._unknownProperties === undefined
        ? {}
        : { unknownProperties: this._unknownProperties }),
      ...(projection === undefined ? {} : { projection }),
      ...(Object.keys(this._views).length === 0
        ? {}
        : { views: { ...this._views } }),
      ...(this._fromQuery === undefined ? {} : { fromQuery: this._fromQuery }),
      ...(storage === undefined ? {} : { facets: { storage } }),
      ...(this._invariants.length === 0
        ? {}
        : { invariants: [...this._invariants] }),
      ...optionalDescription(this._description),
      ...definitionMetadata(this._examples),
      ...optionalOwner(this._group, this._feature),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOrigin(this._origin),
    };
  }
}

function makeSchema<const T extends SchemaFieldMap>(
  fieldsValue: T,
): SchemaDeclaration<T, T> {
  return new SchemaDeclaration(fieldsValue);
}

type EmptySchemaFields = Readonly<Record<never, never>>;

export const schema = Object.assign(makeSchema, {
  fromQuery<F extends RefFieldMap>(query: QueryRef<F>) {
    return new SchemaDeclaration(
      {},
      { query: query.ref(), selectionPath: [] },
    ) as SchemaDeclaration<
      EmptySchemaFields,
      { readonly [K in keyof F]: SchemaFieldLike<InferRefField<F[K]>> }
    >;
  },
  fromQuerySelection(query: QueryRef, ...selectionPath: readonly string[]) {
    return new SchemaDeclaration({}, { query: query.ref(), selectionPath });
  },
});
