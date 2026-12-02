import type { JsonObject, JsonValue } from "#root/src/protocol/contracts.js";

const SUPPORTED_OPTIONS = new Set([
  "strictVariables",
  "strictFilters",
  "outputEscape",
]);

export type LiquidOutputEscape = "none" | "escape" | "json";

export interface LiquidRenderConfiguration {
  readonly strictVariables: boolean;
  readonly strictFilters: boolean;
  readonly outputEscape: LiquidOutputEscape;
}

function booleanOption(
  configuration: JsonObject,
  name: string,
  fallback: boolean,
): boolean {
  const value: JsonValue | undefined = configuration[name];
  if (value === undefined) return fallback;
  if (typeof value !== "boolean") {
    throw new TypeError(`${name} must be a boolean`);
  }
  return value;
}

function outputEscapeOption(configuration: JsonObject): LiquidOutputEscape {
  const value: JsonValue | undefined = configuration.outputEscape;
  if (value === undefined) return "none";
  if (value === "none" || value === "escape" || value === "json") return value;
  throw new TypeError("outputEscape must be one of: escape, json, none");
}

export function parseLiquidConfiguration(
  configuration: JsonObject,
): LiquidRenderConfiguration {
  const unknown = Object.keys(configuration).filter(
    (key) => !SUPPORTED_OPTIONS.has(key),
  );
  if (unknown.length > 0) {
    throw new TypeError(
      `unsupported Liquid configuration: ${unknown.sort().join(", ")}`,
    );
  }

  if (
    configuration.strictVariables === false ||
    configuration.strictFilters === false
  )
    throw new TypeError("Dryv requires strict variables and filters");
  return Object.freeze({
    strictVariables: booleanOption(configuration, "strictVariables", true),
    strictFilters: booleanOption(configuration, "strictFilters", true),
    outputEscape: outputEscapeOption(configuration),
  });
}
