import type { FacetState } from "#/contracts/index";

/** Operation-owned transport mapping. This is not a registered declaration. */
export interface FacetDeclaration {
  toState(): FacetState;
}
