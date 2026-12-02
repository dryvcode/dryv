import type {
  ExplanationKindState,
  ExplanationState,
  ThemeDimensionState,
  ThemeModeState,
  ThemeRoleState,
  ThemeState,
  ThemeTokenKindState,
  ThemeTokenState,
} from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalOrigin,
  optionalOwner,
  optionalSemanticMetadata,
  requireText,
} from "#/foundation/metadata";

export const token = Object.freeze({
  color: (value: string): ThemeTokenState => ({
    kind: "color",
    value: requireText(value, "color token"),
  }),
  dimension: (value: number, unit: "px" | "rem" = "px"): ThemeTokenState => ({
    kind: "dimension",
    value: { value, unit },
  }),
  fontFamily: (...values: readonly string[]): ThemeTokenState => ({
    kind: "font-family",
    value: values.map((value) => requireText(value, "font family")),
  }),
  fontWeight: (value: number): ThemeTokenState => ({
    kind: "font-weight",
    value,
  }),
  duration: (milliseconds: number): ThemeTokenState => ({
    kind: "duration",
    value: milliseconds,
  }),
  cubicBezier: (
    x1: number,
    y1: number,
    x2: number,
    y2: number,
  ): ThemeTokenState => ({ kind: "cubic-bezier", value: [x1, y1, x2, y2] }),
  number: (value: number): ThemeTokenState => ({ kind: "number", value }),
  shadow: (value: {
    readonly color: string;
    readonly offset_x: ThemeDimensionState;
    readonly offset_y: ThemeDimensionState;
    readonly blur: ThemeDimensionState;
    readonly spread: ThemeDimensionState;
  }): ThemeTokenState => ({ kind: "shadow", value }),
  alias: (kind: ThemeTokenKindState, target: string): ThemeTokenState => ({
    kind,
    value: { token: requireText(target, "token alias") },
  }),
});

export function themeMode(
  roles: Readonly<Partial<Record<ThemeRoleState, string>>>,
  selectors: {
    readonly color_scheme?: "light" | "dark";
    readonly contrast?: "standard" | "more";
    readonly density?: "comfortable" | "compact";
  },
): ThemeModeState {
  return {
    ...selectors,
    roles: Object.fromEntries(
      Object.entries(roles).map(([role, value]) => [
        role,
        { token: requireText(value, "theme role token") },
      ]),
    ),
  };
}

export class ThemeDeclaration extends Declaration<"theme"> {
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  readonly tokens: Readonly<Record<string, ThemeTokenState>>;
  readonly roles: Readonly<Partial<Record<ThemeRoleState, string>>>;
  readonly modes: Readonly<Record<string, ThemeModeState>>;

  // Plain fields, not parameter properties: the compiler type-checks this file with erasableSyntaxOnly.
  constructor(
    tokens: Readonly<Record<string, ThemeTokenState>>,
    roles: Readonly<Partial<Record<ThemeRoleState, string>>>,
    modes: Readonly<Record<string, ThemeModeState>> = {},
  ) {
    super("theme");
    this.tokens = tokens;
    this.roles = roles;
    this.modes = modes;
  }

  description(value: string): this {
    this._description = requireText(value, "theme description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "theme tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "theme explanation"));
    return this;
  }

  override toState(): ThemeState {
    return {
      identity: this.identity,
      kind: "theme",
      tokens: Object.fromEntries(
        Object.entries(this.tokens).sort(([a], [b]) => a.localeCompare(b)),
      ),
      roles: Object.fromEntries(
        Object.entries(this.roles)
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([role, value]) => [role, { token: value }]),
      ),
      modes: Object.fromEntries(
        Object.entries(this.modes).sort(([a], [b]) => a.localeCompare(b)),
      ),
      ...optionalDescription(this._description),
      ...optionalOwner(this._group, undefined),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...optionalOrigin(this._origin),
    };
  }
}

export function theme(
  tokens: Readonly<Record<string, ThemeTokenState>>,
  roles: Readonly<Partial<Record<ThemeRoleState, string>>>,
  modes: Readonly<Record<string, ThemeModeState>> = {},
): ThemeDeclaration {
  return new ThemeDeclaration(tokens, roles, modes);
}
