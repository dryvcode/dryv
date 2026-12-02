import type { JsonObject, JsonValue } from "#root/src/protocol/contracts.js";

const SUPPORTED_OPTIONS = new Set([
  "noEscape",
  "strict",
  "assumeObjects",
  "preventIndent",
  "ignoreStandalone",
  "explicitPartialContext",
]);

export interface HandlebarsRenderConfiguration {
  readonly noEscape: boolean;
  readonly strict: boolean;
  readonly assumeObjects: boolean;
  readonly preventIndent: boolean;
  readonly ignoreStandalone: boolean;
  readonly explicitPartialContext: boolean;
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

export function parseHandlebarsConfiguration(
  configuration: JsonObject,
): HandlebarsRenderConfiguration {
  const unknown = Object.keys(configuration).filter(
    (key) => !SUPPORTED_OPTIONS.has(key),
  );
  if (unknown.length > 0) {
    throw new TypeError(
      `unsupported Handlebars configuration: ${unknown.sort().join(", ")}`,
    );
  }

  if (configuration.strict === false)
    throw new TypeError("Dryv requires strict rendering");
  return Object.freeze({
    noEscape: booleanOption(configuration, "noEscape", false),
    strict: booleanOption(configuration, "strict", true),
    assumeObjects: booleanOption(configuration, "assumeObjects", false),
    preventIndent: booleanOption(configuration, "preventIndent", false),
    ignoreStandalone: booleanOption(configuration, "ignoreStandalone", false),
    explicitPartialContext: booleanOption(
      configuration,
      "explicitPartialContext",
      false,
    ),
  });
}
