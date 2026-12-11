import type {
  AuthorSourceLocation,
  DeclarationKind,
  DeclarationRef,
} from "#/contracts/index";

import type { FeatureDeclaration } from "#/composition/feature";
import { callerOrigin } from "#/foundation/origin";
import type { GroupDeclaration } from "#/foundation/group";

export abstract class Declaration<K extends DeclarationKind> {
  readonly identity: symbol;
  readonly kind: K;
  protected _origin?: AuthorSourceLocation;
  protected _group?: GroupDeclaration;
  protected _feature?: FeatureDeclaration;
  protected _label?: string;

  constructor(kind: K) {
    this.kind = kind;
    this.identity = Symbol(`dryv.${kind}`);
    const origin = callerOrigin();
    if (origin !== undefined) this._origin = origin;
  }

  /** Internal identity reference used by registered refs and snapshot lowering. */
  ref(): DeclarationRef<K> {
    return {
      kind: this.kind,
      identity: this.identity,
      ...(this._label === undefined ? {} : { label: this._label }),
    };
  }

  origin(location: AuthorSourceLocation): this {
    if (!location.path.trim()) {
      throw new TypeError("origin path must not be empty");
    }
    if (location.line !== undefined && location.line < 1) {
      throw new TypeError("origin line must be >= 1");
    }
    if (location.column !== undefined && location.column < 1) {
      throw new TypeError("origin column must be >= 1");
    }
    this._origin = { ...location };
    return this;
  }

  /** @internal Group registration owns declaration membership. */
  _registerGroup(value: GroupDeclaration, label?: string): void {
    if (this._group !== undefined && this._group !== value) {
      throw new TypeError("declaration is already registered in another group");
    }
    this._group = value;
    if (label !== undefined) this._label = label;
  }

  /** @internal Feature registration names the owning Feature inside the owning Group. */
  _registerFeature(value: FeatureDeclaration): void {
    if (this._feature !== undefined && this._feature !== value) {
      throw new TypeError(
        "declaration is already registered in another feature",
      );
    }
    this._feature = value;
  }

  abstract toState(): {
    readonly identity: symbol;
    readonly kind: K;
    readonly origin?: AuthorSourceLocation;
  };
}
