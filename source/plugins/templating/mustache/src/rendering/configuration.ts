import type { JsonObject } from "#root/src/protocol/contracts.js";

export type MustacheRenderConfiguration = Readonly<Record<string, never>>;

export function parseMustacheConfiguration(
  configuration: JsonObject,
): MustacheRenderConfiguration {
  const unknown = Object.keys(configuration);
  if (unknown.length > 0) {
    throw new TypeError(
      `unsupported Mustache configuration: ${unknown.sort().join(", ")}`,
    );
  }
  return Object.freeze({});
}
