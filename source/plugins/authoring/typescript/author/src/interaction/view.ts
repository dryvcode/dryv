import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type {
  ExplanationKindState,
  ExplanationState,
  ViewRoleState,
} from "#/contracts/index";
import type {
  DeclarationRef,
  PartState,
  ViewPresentationState,
  ViewState,
} from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import type { SurfaceRef, ValueRef, ViewRef } from "#/foundation/ref";
import {
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  requirePresent,
  requireText,
} from "#/foundation/metadata";
import type { PartDeclaration } from "#/interaction/part";

export type ViewContextMap = Readonly<Record<string, ValueRef>>;
export type PartMap = Readonly<Record<string, PartDeclaration>>;
export type ViewPresentationMap = Readonly<Record<string, SurfaceRef>>;
interface ViewPresentationInput {
  readonly surface: SurfaceRef;
  readonly layout?: "flow" | "master-detail";
  readonly peers?: readonly ViewRef[];
}

export class ViewDeclaration<
  TContext extends ViewContextMap = Record<string, never>,
  TParts extends PartMap = Record<string, never>,
  TPresentations extends ViewPresentationMap = Record<string, never>,
> extends Declaration<"view"> {
  declare readonly __parts?: TParts;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  private _role?: ViewRoleState;
  private _context: ViewContextMap = {};
  private _parts: PartMap = {};
  private _presentations: Readonly<Record<string, ViewPresentationInput>> = {};

  constructor() {
    super("view");
  }

  description(value: string): this {
    this._description = requireText(value, "view description");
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

  role(value: ViewRoleState): this {
    this._role = value;
    return this;
  }

  context<K extends string, V extends ValueRef>(
    name: K,
    value: V,
  ): ViewDeclaration<
    TContext & Readonly<Record<K, V>>,
    TParts,
    TPresentations
  > {
    const key = requireText(name, "view context name");
    if (this._context[key] !== undefined) {
      throw new TypeError(`duplicate view context name: ${key}`);
    }
    this._context = { ...this._context, [key]: value };
    return this as unknown as ViewDeclaration<
      TContext & Readonly<Record<K, V>>,
      TParts,
      TPresentations
    >;
  }

  contexts<const T extends ViewContextMap>(
    values: T,
  ): ViewDeclaration<TContext & T, TParts, TPresentations> {
    for (const [name, value] of Object.entries(values)) {
      this.context(name, value);
    }
    return this as unknown as ViewDeclaration<
      TContext & T,
      TParts,
      TPresentations
    >;
  }

  hasContext(name: string): boolean {
    return this._context[name] !== undefined;
  }

  part<K extends string, V extends PartDeclaration>(
    name: K,
    value: V,
  ): ViewDeclaration<
    TContext,
    TParts & Readonly<Record<K, V>>,
    TPresentations
  > {
    const key = requireText(name, "part name");
    if (this._parts[key] !== undefined) {
      throw new TypeError(`duplicate view part name: ${key}`);
    }
    value.attach(this);
    this._parts = { ...this._parts, [key]: value };
    return this as unknown as ViewDeclaration<
      TContext,
      TParts & Readonly<Record<K, V>>,
      TPresentations
    >;
  }

  parts<const T extends PartMap>(
    values: T,
  ): ViewDeclaration<TContext, TParts & T, TPresentations> {
    for (const [name, value] of Object.entries(values)) {
      this.part(name, value);
    }
    return this as unknown as ViewDeclaration<
      TContext,
      TParts & T,
      TPresentations
    >;
  }

  presentation<K extends string, V extends SurfaceRef>(
    name: K,
    surface: V,
    options: Omit<ViewPresentationInput, "surface"> = {},
  ): ViewDeclaration<
    TContext,
    TParts,
    TPresentations & Readonly<Record<K, V>>
  > {
    const key = requireText(name, "view presentation name");
    if (this._presentations[key] !== undefined) {
      throw new TypeError(`duplicate view presentation name: ${key}`);
    }
    this._presentations = {
      ...this._presentations,
      [key]: { surface, ...options },
    };
    return this as unknown as ViewDeclaration<
      TContext,
      TParts,
      TPresentations & Readonly<Record<K, V>>
    >;
  }

  presentations<const T extends ViewPresentationMap>(
    values: T,
  ): ViewDeclaration<TContext, TParts, TPresentations & T> {
    for (const [name, surface] of Object.entries(values)) {
      this.presentation(name, surface);
    }
    return this as unknown as ViewDeclaration<
      TContext,
      TParts,
      TPresentations & T
    >;
  }

  override ref(): DeclarationRef<"view"> {
    return { kind: "view", identity: this.identity };
  }

  override toState(): ViewState {
    const context = Object.fromEntries(
      Object.entries(this._context)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, value]) => [name, value.ref()]),
    );
    const parts: Record<string, PartState> = {};
    for (const key of Object.keys(this._parts).sort()) {
      parts[key] = requirePresent(
        this._parts[key],
        `view part ${key}`,
      ).toState();
    }
    const presentations: Record<string, ViewPresentationState> = {};
    for (const key of Object.keys(this._presentations).sort()) {
      const presentation = requirePresent(
        this._presentations[key],
        `view presentation ${key}`,
      );
      presentations[key] = {
        surface: presentation.surface.ref(),
        ...(presentation.layout === undefined
          ? {}
          : { layout: presentation.layout }),
        ...(presentation.peers === undefined
          ? {}
          : { peers: presentation.peers.map((peer) => peer.ref()) }),
      };
    }
    return {
      identity: this.identity,
      kind: "view",
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...(this._role === undefined ? {} : { role: this._role }),
      context,
      parts,
      presentations,
      ...optionalDescription(this._description),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
    };
  }
}

export function view(): ViewDeclaration {
  return new ViewDeclaration();
}
