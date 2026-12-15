import type { RpcFacetState } from "#/contracts/index";
import { requireText } from "#/foundation/metadata";
import type { FacetDeclaration } from "#/interfaces/facet";

export class RpcFacetDeclaration implements FacetDeclaration {
  readonly #method?: string;
  private _description?: string;

  constructor(method?: string) {
    if (method !== undefined) this.#method = requireText(method, "rpc method");
  }

  description(value: string): this {
    this._description = requireText(value, "rpc facet description");
    return this;
  }

  toState(): RpcFacetState {
    return {
      kind: "rpc",
      ...(this._description === undefined
        ? {}
        : { description: this._description }),
      ...(this.#method === undefined ? {} : { method: this.#method }),
    };
  }
}

/** Expose an Operation over JSON-RPC. Without `method` it is `<feature>.<operation>`. */
export function rpc(method?: string): RpcFacetDeclaration {
  return new RpcFacetDeclaration(method);
}
