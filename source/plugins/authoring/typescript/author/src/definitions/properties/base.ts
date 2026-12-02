import type { ExplanationKindState, ExplanationState } from "#/contracts/index";
import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type {
  CanonicalValue,
  PropertyDeclarationKind,
  PropertyDefinitionMetadataState,
  QueryDomain,
} from "#/contracts/index";
import { definitionMetadata } from "#/definitions/properties/metadata";
import { Declaration } from "#/foundation/declaration";
import {
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  requireText,
} from "#/foundation/metadata";
import type { PropertyRef } from "#/foundation/ref";
import type { ValueDeclaration } from "#/foundation/value-declaration";

export interface PropertyLifecycleInput {
  readonly since: string;
  readonly reason: string;
  readonly replacedBy?: PropertyRef<
    PropertyDeclarationKind,
    unknown,
    QueryDomain
  >;
}

export abstract class PropertyDeclarationBase<
    K extends PropertyDeclarationKind,
    T,
    D extends QueryDomain,
  >
  extends Declaration<K>
  implements ValueDeclaration<T, D>
{
  declare readonly __value?: T;
  declare readonly __queryDomain?: D;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  protected _examples: CanonicalValue[] = [];
  private _deprecated?: PropertyDefinitionMetadataState["deprecated"];
  private _removed = false;

  protected constructor(kind: K) {
    super(kind);
  }

  description(value: string): this {
    this._description = requireText(value, "property description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "explanation"));
    return this;
  }

  examples(...values: readonly T[]): this {
    this._examples = [...values] as unknown as CanonicalValue[];
    return this;
  }

  deprecated(value: PropertyLifecycleInput): this {
    this._deprecated = {
      since: requireText(value.since, "property deprecation since"),
      reason: requireText(value.reason, "property deprecation reason"),
      ...(value.replacedBy === undefined
        ? {}
        : { replacedBy: value.replacedBy.ref() }),
    };
    return this;
  }

  removed(value: PropertyLifecycleInput): this {
    this.deprecated(value);
    this._removed = true;
    return this;
  }

  protected propertyMetadataState(): PropertyDefinitionMetadataState {
    return {
      ...optionalDescription(this._description),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...definitionMetadata(this._examples),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
      ...(this._deprecated === undefined
        ? {}
        : { deprecated: { ...this._deprecated } }),
      removed: this._removed,
    };
  }
}
