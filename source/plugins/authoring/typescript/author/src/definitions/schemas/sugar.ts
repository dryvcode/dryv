import type {
  PropertyDeclarationKind,
  QueryDomain,
  RelationLifecycleState,
} from "#/contracts/index";
import {
  field,
  self,
  type SchemaFieldReferenceInput,
  type SchemaFieldSpec,
} from "#/definitions/schemas/field";
import type { PropertyRef, SchemaFieldRef } from "#/foundation/ref";
import { relation } from "#/definitions/schemas/relation";

/** Anything that can name one of its fields as a relation target (a schema declaration or ref). */
export interface RelationTarget {
  field(name: never): SchemaFieldRef<unknown>;
}

export interface BelongsToOptions {
  /** Target field, default `"id"`. */
  readonly to?: string;
  readonly onDelete?: RelationLifecycleState;
  readonly onUpdate?: RelationLifecycleState;
}

export interface BelongsToDefaults {
  readonly onDelete?: RelationLifecycleState;
  readonly onUpdate?: RelationLifecycleState;
}

/**
 * A many-to-one reference field. `key` is the property of the target key (for example the shared
 * Id), `target` is the schema it points at, or `self` for a self-reference. Lifecycle defaults to
 * `restrict` and is always written explicitly into the compiled contract.
 *
 *     scheme_id: belongsTo(Scheme, Id)
 *     parent_id: belongsTo(self, Id).maybe()
 */
export function belongsTo<
  K extends PropertyDeclarationKind,
  T,
  D extends QueryDomain,
>(
  target: RelationTarget | (() => RelationTarget) | typeof self,
  key: PropertyRef<K, T, D>,
  options: BelongsToOptions = {},
  defaults: BelongsToDefaults = {},
): SchemaFieldSpec<T, D> {
  const to = options.to ?? "id";
  type Named = { field(name: string): SchemaFieldRef<unknown> };
  const reference: SchemaFieldReferenceInput =
    target === self
      ? self(to)
      : typeof target === "function"
        ? () =>
            ((target as () => RelationTarget)() as unknown as Named).field(to)
        : (target as unknown as Named).field(to);
  return field(key).relation({
    target: reference,
    cardinality: relation.manyToOne(),
    onDelete: options.onDelete ?? defaults.onDelete ?? "restrict",
    onUpdate: options.onUpdate ?? defaults.onUpdate ?? "restrict",
  });
}

/** Bind the key property (and optional lifecycle defaults) once for a whole project or file. */
export function belongsToUsing<
  K extends PropertyDeclarationKind,
  T,
  D extends QueryDomain,
>(key: PropertyRef<K, T, D>, defaults: BelongsToDefaults = {}) {
  return (
    target: RelationTarget | (() => RelationTarget) | typeof self,
    options: BelongsToOptions = {},
  ): SchemaFieldSpec<T, D> => belongsTo(target, key, options, defaults);
}
