import Handlebars from "handlebars";

import type { JsonObject } from "#root/src/protocol/contracts.js";
import { parseHandlebarsConfiguration } from "./configuration.ts";

export interface HandlebarsRenderRequest {
  readonly template: string;
  readonly context: JsonObject;
  readonly configuration: JsonObject;
}

export class HandlebarsRenderer {
  readonly #environment = Handlebars.create();

  render(request: HandlebarsRenderRequest): string {
    const options = parseHandlebarsConfiguration(request.configuration);
    const compiled = this.#environment.compile(request.template, {
      noEscape: options.noEscape,
      strict: options.strict,
      assumeObjects: options.assumeObjects,
      preventIndent: options.preventIndent,
      ignoreStandalone: options.ignoreStandalone,
      explicitPartialContext: options.explicitPartialContext,
      knownHelpersOnly: true,
    });

    return compiled(request.context, {
      allowProtoMethodsByDefault: false,
      allowProtoPropertiesByDefault: false,
      allowCallsToHelperMissing: false,
    });
  }
}
