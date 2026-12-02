import type {
  QueryDomain,
  ValueTargetKind,
  ValueTargetRef,
} from "#/contracts/index";

export interface ValueDeclaration<T, D extends QueryDomain = "complex"> {
  readonly kind: ValueTargetKind;
  readonly identity: symbol;
  readonly __value?: T;
  readonly __queryDomain?: D;
  ref(): ValueTargetRef;
}
