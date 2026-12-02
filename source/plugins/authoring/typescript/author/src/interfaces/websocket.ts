import type { WebSocketFacetState } from "#/contracts/index";
import { requireText } from "#/foundation/metadata";
import type { FacetDeclaration } from "#/interfaces/facet";

export class WebSocketFacetDeclaration implements FacetDeclaration {
  readonly #path: string;
  private _description?: string;

  constructor(pathValue: string) {
    this.#path = requireText(pathValue, "websocket path");
  }

  description(value: string): this {
    this._description = requireText(value, "websocket facet description");
    return this;
  }

  toState(): WebSocketFacetState {
    return {
      kind: "websocket",
      ...(this._description === undefined
        ? {}
        : { description: this._description }),
      path: this.#path,
    };
  }
}

export function websocket(pathValue: string): WebSocketFacetDeclaration {
  return new WebSocketFacetDeclaration(pathValue);
}
