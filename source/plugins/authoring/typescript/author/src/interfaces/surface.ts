import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type { ExplanationKindState, ExplanationState } from "#/contracts/index";
import type { SurfaceKind, SurfaceState } from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import {
  optionalDescription,
  optionalGroup,
  optionalOrigin,
  requireText,
} from "#/foundation/metadata";

export class SurfaceDeclaration extends Declaration<"surface"> {
  readonly #surfaceKind: SurfaceKind;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  constructor(kind: SurfaceKind) {
    super("surface");
    this.#surfaceKind = kind;
  }

  description(value: string): this {
    this._description = requireText(value, "surface description");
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

  override toState(): SurfaceState {
    return {
      identity: this.identity,
      kind: "surface",
      ...optionalSemanticMetadata(this._tags, this._explanations),
      surfaceKind: this.#surfaceKind,
      ...optionalDescription(this._description),
      ...optionalGroup(this._group),
      ...optionalOrigin(this._origin),
    };
  }
}

export const surface = {
  web: (): SurfaceDeclaration => new SurfaceDeclaration("web"),
  mobile: (): SurfaceDeclaration => new SurfaceDeclaration("mobile"),
  desktop: (): SurfaceDeclaration => new SurfaceDeclaration("desktop"),
  cli: (): SurfaceDeclaration => new SurfaceDeclaration("cli"),
  embedded: (): SurfaceDeclaration => new SurfaceDeclaration("embedded"),
};
