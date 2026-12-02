import type {
  ThemeModeState,
  ThemeState,
  ThemeTokenState,
  ThemeTokenValueState,
} from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { group, semanticMetadata } from "#/mapping/shared";

function tokenValue(value: ThemeTokenValueState): JsonValue {
  if (typeof value === "string" || typeof value === "number") return value;
  if ("length" in value) return [...value];
  if ("token" in value) return { token: value.token };
  if ("unit" in value) return { value: value.value, unit: value.unit };
  return {
    color: value.color,
    offset_x: tokenValue(value.offset_x),
    offset_y: tokenValue(value.offset_y),
    blur: tokenValue(value.blur),
    spread: tokenValue(value.spread),
  };
}

function tokenState(value: ThemeTokenState): JsonObject {
  return { kind: value.kind, value: tokenValue(value.value) };
}

function roles(
  value: ThemeState["roles"] | ThemeModeState["roles"],
): JsonObject {
  return Object.fromEntries(
    Object.entries(value)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([role, reference]) => [role, { token: reference.token }]),
  );
}

export function compileTheme(
  value: ThemeState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = {
    tokens: Object.fromEntries(
      Object.entries(value.tokens)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, token]) => [name, tokenState(token)]),
    ),
    roles: roles(value.roles),
    modes: Object.fromEntries(
      Object.entries(value.modes)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, mode]) => [
          name,
          {
            ...(mode.color_scheme === undefined
              ? {}
              : { color_scheme: mode.color_scheme }),
            ...(mode.contrast === undefined ? {} : { contrast: mode.contrast }),
            ...(mode.density === undefined ? {} : { density: mode.density }),
            roles: roles(mode.roles),
          },
        ]),
    ),
  };
  if (value.description !== undefined) result.description = value.description;
  group(value, resolver, result);
  semanticMetadata(value, result);
  return result;
}
