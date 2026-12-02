import Mustache from "mustache";

import type { JsonObject } from "#root/src/protocol/contracts.js";
import { parseMustacheConfiguration } from "./configuration.ts";

export interface MustacheRenderRequest {
  readonly template: string;
  readonly context: JsonObject;
  readonly configuration: JsonObject;
}

export class MustacheRenderer {
  render(request: MustacheRenderRequest): string {
    parseMustacheConfiguration(request.configuration);
    return Mustache.render(request.template, request.context);
  }
}
