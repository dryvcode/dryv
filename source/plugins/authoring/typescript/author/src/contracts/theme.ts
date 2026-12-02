import type {
  AuthorSourceLocation,
  DeclarationRef,
  SemanticMetadataState,
} from "#/contracts/foundation";

export type ThemeTokenKindState =
  | "color"
  | "dimension"
  | "font-family"
  | "font-weight"
  | "duration"
  | "cubic-bezier"
  | "number"
  | "shadow";

export interface ThemeTokenAliasState {
  readonly token: string;
}

export interface ThemeDimensionState {
  readonly value: number;
  readonly unit: "px" | "rem";
}

export interface ThemeShadowState {
  readonly color: string;
  readonly offset_x: ThemeDimensionState;
  readonly offset_y: ThemeDimensionState;
  readonly blur: ThemeDimensionState;
  readonly spread: ThemeDimensionState;
}

export type ThemeTokenValueState =
  | string
  | number
  | readonly string[]
  | readonly [number, number, number, number]
  | ThemeDimensionState
  | ThemeShadowState
  | ThemeTokenAliasState;

export interface ThemeTokenState {
  readonly kind: ThemeTokenKindState;
  readonly value: ThemeTokenValueState;
}

export type ThemeRoleState =
  | "content.primary"
  | "content.inverse"
  | "surface.background"
  | "surface.elevated"
  | "action.primary"
  | "action.danger"
  | "border.default"
  | "focus.indicator"
  | "content.muted"
  | "surface.sunken"
  | "surface.glass"
  | "surface.glassStrong"
  | "border.glass"
  | "action.accent"
  | "status.success";

export interface ThemeRoleRefState {
  readonly token: string;
}

export interface ThemeModeState {
  readonly color_scheme?: "light" | "dark";
  readonly contrast?: "standard" | "more";
  readonly density?: "comfortable" | "compact";
  readonly roles: Readonly<Partial<Record<ThemeRoleState, ThemeRoleRefState>>>;
}

export interface ThemeState extends SemanticMetadataState {
  readonly identity: symbol;
  readonly kind: "theme";
  readonly group?: DeclarationRef<"group">;
  readonly description?: string;
  readonly tokens: Readonly<Record<string, ThemeTokenState>>;
  readonly roles: Readonly<Partial<Record<ThemeRoleState, ThemeRoleRefState>>>;
  readonly modes: Readonly<Record<string, ThemeModeState>>;
  readonly origin?: AuthorSourceLocation;
}
