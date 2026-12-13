import type {
  DeclarationRef,
  IndexMethod,
  SchemaStorageConstraintState,
  SchemaStorageFacetState,
  SchemaStorageIndexState,
  StorageHookState,
  StorageKindState,
  StoragePartitioningState,
} from "#/contracts/index";
import { requireText } from "#/foundation/metadata";
import type { ExpressionRef, OperationRef } from "#/foundation/ref";

export interface StorageIndexInput<K extends string = string> {
  readonly nullsNotDistinct?: true;
  readonly description?: string;
  readonly fields: readonly K[];
  readonly name?: string;
  readonly unique?: boolean;
  readonly method?: IndexMethod;
  /** Boolean predicate limiting which rows belong to this index. */
  readonly where?: ExpressionRef<boolean>;
  /** Operator class applied to every column (for example a pattern class). */
  readonly operatorClass?: string;
  /** Full-text configuration; needs method gin or gist and one field. */
  readonly textSearch?: string;
}

function lazySchemaRef(
  target:
    | { ref(): DeclarationRef<"schema"> }
    | (() => { ref(): DeclarationRef<"schema"> }),
): DeclarationRef<"schema"> {
  if (typeof target !== "function") return target.ref();
  return {
    kind: "schema",
    get identity() {
      return target().ref().identity;
    },
  };
}

function identifier(value: string, label: string): string {
  if (!/^[a-z][a-z0-9_]*$/.test(value)) {
    throw new TypeError(`${label} must be a lowercase identifier`);
  }
  return value;
}

function checkFullText(
  fields: readonly string[],
  unique: boolean,
  method: string,
  operatorClass: string | undefined,
): void {
  if (
    (method !== "gin" && method !== "gist") ||
    fields.length !== 1 ||
    unique ||
    operatorClass !== undefined
  ) {
    throw new TypeError(
      "a full-text index needs method gin or gist, one field, no unique flag and no operator class",
    );
  }
}

export class StorageFacet<K extends string = never> {
  declare readonly __fields?: K;
  readonly #name: string | undefined;
  private _partitioning?: StoragePartitioningState;
  private _kind: StorageKindState = "persistent";
  private _namespace?: string;
  private _renamedFrom?: string;
  private _store?: string;
  private _primaryKey?: string[];
  private _indexes: SchemaStorageIndexState[] = [];
  private _hooks: StorageHookState[] = [];
  hook(
    name: string,
    value: Omit<StorageHookState, "name" | "operation"> & {
      readonly operation: OperationRef;
    },
  ): this {
    if (
      !/^[A-Za-z][A-Za-z0-9_]*$/.test(name) ||
      this._hooks.some((hook) => hook.name === name)
    )
      throw new TypeError("Hook names must be unique portable identifiers");
    const unavailable =
      value.event === "insert"
        ? "previous"
        : value.event === "delete"
          ? "current"
          : undefined;
    if (
      Object.values(value.inputs).some(
        (binding) => binding.source === unavailable,
      )
    )
      throw new TypeError("Hook binding reads an unavailable change row");
    this._hooks.push({ ...value, name, operation: value.operation.ref() });
    return this;
  }
  private _constraints: SchemaStorageConstraintState[] = [];

  constructor(name?: string) {
    this.#name =
      name === undefined ? undefined : requireText(name, "storage name");
  }

  /** Logical storage namespace, such as a database schema. Defaults from the group. */
  namespace(value: string): this {
    if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(value)) {
      throw new TypeError(
        "storage namespace must start with a letter and use letters, digits or _",
      );
    }
    this._namespace = value;
    return this;
  }

  /** The table name this storage had before, so that its rows move with it. */
  renamedFrom(value: string): this {
    this._renamedFrom = requireText(value, "previous storage name");
    return this;
  }

  store(value: string): this {
    this._store = requireText(value, "store name");
    return this;
  }

  partitioning<const P extends StoragePartitioningState>(
    value: P,
  ): StorageFacet<K | P["keys"][number]> {
    if (
      value.keys.length === 0 ||
      new Set(value.keys).size !== value.keys.length ||
      value.keys.some((key) => !key)
    )
      throw new TypeError("partition keys must be nonempty and unique");
    this._partitioning = structuredClone(value);
    return this as unknown as StorageFacet<K | P["keys"][number]>;
  }

  kind(value: StorageKindState): this {
    this._kind = value;
    return this;
  }

  primaryKey<const F extends string>(
    ...fields: readonly F[]
  ): StorageFacet<K | F> {
    if (fields.length === 0) {
      throw new TypeError("primary key requires at least one field");
    }
    if (new Set(fields).size !== fields.length) {
      throw new TypeError("primary key fields must be unique");
    }
    this._primaryKey = [...fields];
    return this as unknown as StorageFacet<K | F>;
  }

  indexes<const V extends readonly StorageIndexInput<string>[]>(
    ...values: V
  ): StorageFacet<K | V[number]["fields"][number]> {
    // Indexes already declared by `index(...)`, `unique(...)` or an earlier `indexes(...)` stay: replacing
    // them silently dropped unique keys.
    const mapped: SchemaStorageIndexState[] = [...this._indexes];
    const names = new Set<string>(
      this._indexes.flatMap((index) =>
        index.name === undefined ? [] : [index.name],
      ),
    );
    const signatures: SchemaStorageIndexState[] = [...this._indexes];
    for (const value of values) {
      if (value.fields.length === 0) {
        throw new TypeError("storage index fields must not be empty");
      }
      if (new Set(value.fields).size !== value.fields.length) {
        throw new TypeError("storage index fields must be unique");
      }
      const name =
        value.name === undefined
          ? undefined
          : requireText(value.name, "storage index name");
      if (name !== undefined) {
        if (names.has(name)) {
          throw new TypeError(`duplicate storage index name: ${name}`);
        }
        names.add(name);
      }
      const fields = [...value.fields];
      const unique = value.unique ?? false;
      if (value.nullsNotDistinct && !unique)
        throw new TypeError("nullsNotDistinct requires a unique index");
      const method = value.method ?? "btree";
      const where = value.where?.ref();
      const operatorClass =
        value.operatorClass === undefined
          ? undefined
          : identifier(value.operatorClass, "index operator class");
      const textSearch =
        value.textSearch === undefined
          ? undefined
          : identifier(value.textSearch, "index text search configuration");
      if (textSearch !== undefined)
        checkFullText(fields, unique, method, operatorClass);
      if (
        signatures.some(
          (index) =>
            index.unique === unique &&
            !!index.nullsNotDistinct === !!value.nullsNotDistinct &&
            (index.method ?? "btree") === method &&
            index.where?.identity === where?.identity &&
            index.operatorClass === operatorClass &&
            index.textSearch === textSearch &&
            index.fields.length === fields.length &&
            index.fields.every((field, position) => field === fields[position]),
        )
      ) {
        throw new TypeError("duplicate storage index definition");
      }
      const index: SchemaStorageIndexState = {
        ...(value.description === undefined
          ? {}
          : {
              description: requireText(value.description, "index description"),
            }),
        fields,
        ...(name === undefined ? {} : { name }),
        unique,
        ...(value.nullsNotDistinct ? { nullsNotDistinct: true as const } : {}),
        ...(method === "btree" ? {} : { method }),
        ...(where === undefined ? {} : { where }),
        ...(operatorClass === undefined ? {} : { operatorClass }),
        ...(textSearch === undefined ? {} : { textSearch }),
      };
      signatures.push(index);
      mapped.push(index);
    }
    this._indexes = mapped;
    return this as unknown as StorageFacet<K | V[number]["fields"][number]>;
  }

  #appendIndex(fields: readonly string[], unique: boolean): void {
    if (fields.length === 0) {
      throw new TypeError("storage index fields must not be empty");
    }
    if (new Set(fields).size !== fields.length) {
      throw new TypeError("storage index fields must be unique");
    }
    if (
      this._indexes.some(
        (index) =>
          index.unique === unique &&
          !index.nullsNotDistinct &&
          (index.method ?? "btree") === "btree" &&
          index.where === undefined &&
          index.fields.length === fields.length &&
          index.fields.every((field, position) => field === fields[position]),
      )
    ) {
      throw new TypeError("duplicate storage index definition");
    }
    this._indexes.push({ fields: [...fields], unique });
  }

  /** Add a non-unique index over `fields` (in order). The index name is generated. */
  index<const F extends string>(...fields: readonly F[]): StorageFacet<K | F> {
    this.#appendIndex(fields, false);
    return this as unknown as StorageFacet<K | F>;
  }

  /** Add a unique index over `fields` (in order). The index name is generated. */
  unique<const F extends string>(...fields: readonly F[]): StorageFacet<K | F> {
    this.#appendIndex(fields, true);
    return this as unknown as StorageFacet<K | F>;
  }

  /** Make null key values equal for the last unique index. */
  nullsNotDistinct(): this {
    const last = this._indexes[this._indexes.length - 1];
    if (!last?.unique)
      throw new TypeError("nullsNotDistinct must follow a unique index");
    this._indexes[this._indexes.length - 1] = {
      ...last,
      nullsNotDistinct: true,
    };
    return this;
  }

  /** Select the access method for the index added last. */
  using(method: IndexMethod): this {
    const last = this._indexes[this._indexes.length - 1];
    if (last === undefined) {
      throw new TypeError("using must follow an index declaration");
    }
    this._indexes[this._indexes.length - 1] = { ...last, method };
    return this;
  }

  /** Apply an operator class to every column of the index added last. */
  opClass(name: string): this {
    const last = this._indexes[this._indexes.length - 1];
    if (last === undefined) {
      throw new TypeError("opClass must follow an index declaration");
    }
    this._indexes[this._indexes.length - 1] = {
      ...last,
      operatorClass: identifier(name, "index operator class"),
    };
    return this;
  }

  /** Add a full-text index over one text field, parsed with the text-search configuration `config`. */
  fullText<const F extends string>(
    field: F,
    config: string,
    method: "gin" | "gist" = "gin",
  ): StorageFacet<K | F> {
    const textSearch = identifier(config, "index text search configuration");
    checkFullText([field], false, method, undefined);
    this._indexes.push({ fields: [field], unique: false, method, textSearch });
    return this as unknown as StorageFacet<K | F>;
  }

  /** Limit the index added last to rows where `rule` holds (a partial index). */
  where(rule: ExpressionRef<boolean>): this {
    const last = this._indexes[this._indexes.length - 1];
    if (last === undefined) {
      throw new TypeError("where must follow index(...) or unique(...)");
    }
    if (last.where !== undefined) {
      throw new TypeError("the last storage index already has a where rule");
    }
    this._indexes[this._indexes.length - 1] = { ...last, where: rule.ref() };
    return this;
  }

  #addConstraint(value: SchemaStorageConstraintState): void {
    if (this._constraints.some((item) => item.name === value.name)) {
      throw new TypeError(`duplicate storage constraint name: ${value.name}`);
    }
    this._constraints.push(value);
  }

  describeConstraint(name: string, description: string): this {
    const position = this._constraints.findIndex(
      (constraint) => constraint.name === name,
    );
    const constraint = this._constraints[position];
    if (constraint === undefined)
      throw new TypeError(`unknown storage constraint: ${name}`);
    this._constraints[position] = {
      ...constraint,
      description: requireText(description, "constraint description"),
    };
    return this;
  }

  /** Following the self-referencing `field` (for example a parent) must never return to the same row. */
  acyclic<const F extends string>(
    name: string,
    value: { readonly field: F },
  ): this {
    this.#addConstraint({
      name: requireText(name, "storage constraint name"),
      kind: "acyclic",
      field: requireText(value.field, "storage constraint field"),
    });
    return this;
  }

  /**
   * Where the self-referencing `field` is set, the row it points to must have the same values for
   * every `match` field (for example a superseding value stays in the same scheme).
   */
  sameAs<const F extends string>(
    name: string,
    value: { readonly field: F; readonly match: readonly F[] },
  ): this {
    const match = [...value.match];
    if (match.length === 0 || new Set(match).size !== match.length) {
      throw new TypeError("sameAs match must list unique fields");
    }
    this.#addConstraint({
      name: requireText(name, "storage constraint name"),
      kind: "same-as",
      field: requireText(value.field, "storage constraint field"),
      match,
    });
    return this;
  }

  /**
   * A composite foreign key: the tuple `fields` of this schema must match a row of `target` on
   * `targetFields`. Use it when a relation must also agree on an owner, for example a capture's
   * document must belong to the capture's source:
   * `references("DocumentOfSameSource", { fields: ["documentId", "sourceId"], target: Documents, targetFields: ["id", "sourceId"] })`.
   * The target needs a unique key over `targetFields`; the pack adds it. When any of `fields` is null
   * the row is not checked (standard SQL composite-key behaviour).
   */
  references<const F extends string>(
    name: string,
    value: {
      readonly fields: readonly F[];
      readonly target:
        | { ref(): DeclarationRef<"schema"> }
        | (() => { ref(): DeclarationRef<"schema"> });
      readonly targetFields: readonly string[];
    },
  ): this {
    const fields = [...value.fields];
    const targetFields = [...value.targetFields];
    if (
      fields.length === 0 ||
      fields.length !== targetFields.length ||
      new Set(fields).size !== fields.length ||
      new Set(targetFields).size !== targetFields.length
    ) {
      throw new TypeError(
        "references needs equal-length, non-empty lists of unique fields",
      );
    }
    this.#addConstraint({
      name: requireText(name, "storage constraint name"),
      kind: "references",
      fields,
      // A thunk allows forward references; the identity is read when the schema is built.
      target: lazySchemaRef(value.target),
      targetFields,
    });
    return this;
  }

  /**
   * Rows with the same `scope` values must not have overlapping windows. The window is half-open,
   * `[from, until)`, and a null `until` is an open window. Null scope values compare equal, so two
   * rows with no country, for example, are in the same scope.
   */
  noOverlap<const F extends string>(
    name: string,
    value: {
      readonly scope?: readonly F[];
      readonly from: F;
      readonly until: F;
      /** Boolean predicate limiting which rows the rule applies to. */
      readonly where?: ExpressionRef<boolean>;
    },
  ): this {
    const constraintName = requireText(name, "storage constraint name");
    const scope = [...(value.scope ?? [])];
    if (new Set(scope).size !== scope.length) {
      throw new TypeError("storage constraint scope fields must be unique");
    }
    this.#addConstraint({
      name: constraintName,
      kind: "no-overlap",
      scope,
      start: requireText(value.from, "storage constraint from"),
      end: requireText(value.until, "storage constraint until"),
      ...(value.where === undefined ? {} : { where: value.where.ref() }),
    });
    return this;
  }

  toState(): SchemaStorageFacetState {
    return {
      ...(this.#name === undefined ? {} : { name: this.#name }),
      ...(this._store === undefined ? {} : { store: this._store }),
      ...(this._namespace === undefined ? {} : { namespace: this._namespace }),
      ...(this._renamedFrom === undefined
        ? {}
        : { renamedFrom: this._renamedFrom }),
      ...(this._partitioning === undefined
        ? {}
        : { partitioning: structuredClone(this._partitioning) }),
      kind: this._kind,
      ...(this._hooks.length ? { hooks: this._hooks } : {}),
      ...(this._primaryKey === undefined
        ? {}
        : { primaryKey: [...this._primaryKey] }),
      ...(this._indexes.length === 0
        ? {}
        : {
            indexes: this._indexes.map((index) => ({
              ...(index.description === undefined
                ? {}
                : { description: index.description }),
              fields: [...index.fields],
              ...(index.name === undefined ? {} : { name: index.name }),
              unique: index.unique,
              ...(index.nullsNotDistinct
                ? { nullsNotDistinct: true as const }
                : {}),
              ...(index.method === undefined ? {} : { method: index.method }),
              ...(index.where === undefined ? {} : { where: index.where }),
              ...(index.operatorClass === undefined
                ? {}
                : { operatorClass: index.operatorClass }),
              ...(index.textSearch === undefined
                ? {}
                : { textSearch: index.textSearch }),
            })),
          }),
      ...(this._constraints.length === 0
        ? {}
        : {
            constraints: this._constraints.map((item) =>
              item.kind === "no-overlap"
                ? { ...item, scope: [...item.scope] }
                : item.kind === "same-as"
                  ? { ...item, match: [...item.match] }
                  : item.kind === "references"
                    ? {
                        ...item,
                        fields: [...item.fields],
                        targetFields: [...item.targetFields],
                      }
                    : { ...item },
            ),
          }),
    };
  }
}

export function storage(name?: string): StorageFacet<never> {
  return new StorageFacet<never>(name);
}
