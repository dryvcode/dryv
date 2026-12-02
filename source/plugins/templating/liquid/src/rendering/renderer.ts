import { Liquid } from "liquidjs";

import type { JsonObject } from "#root/src/protocol/contracts.js";
import {
  parseLiquidConfiguration,
  type LiquidRenderConfiguration,
} from "./configuration.ts";

const AMBIENT_DATE_FILTERS = Object.freeze([
  "date",
  "date_to_xmlschema",
  "date_to_rfc822",
  "date_to_string",
  "date_to_long_string",
]);

export interface LiquidRenderRequest {
  readonly template: string;
  readonly context: JsonObject;
  readonly configuration: JsonObject;
}

function createEnvironment(options: LiquidRenderConfiguration): Liquid {
  const outputEscape =
    options.outputEscape === "none"
      ? {}
      : { outputEscape: options.outputEscape };
  const environment = new Liquid({
    strictVariables: options.strictVariables,
    strictFilters: options.strictFilters,
    ownPropertyOnly: true,
    templates: {},
    cache: false,
    ...outputEscape,
  });

  for (const filterName of AMBIENT_DATE_FILTERS) {
    environment.registerFilter(filterName, () => {
      throw new TypeError(
        `Liquid filter ${JSON.stringify(filterName)} is disabled because Dryv rendering cannot depend on ambient time`,
      );
    });
  }

  return environment;
}

export class LiquidRenderer {
  render(request: LiquidRenderRequest): string {
    const options = parseLiquidConfiguration(request.configuration);
    const environment = createEnvironment(options);
    return String(
      environment.parseAndRenderSync(request.template, request.context),
    );
  }
}
