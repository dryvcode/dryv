import type {
  AuthorSourceLocation,
  DeclarationRef,
  PropertyDeclarationKind,
} from "#/contracts/foundation";
import type { SchemaFieldRefState } from "#/contracts/definitions";

export interface QueryRelationState {
  readonly field: SchemaFieldRefState;
  readonly direction: "forward" | "reverse";
}

export interface QueryColumnState {
  readonly path: readonly QueryRelationState[];
  readonly field: SchemaFieldRefState;
}

export type QueryComparisonOperator =
  | "equal"
  | "less-than"
  | "less-than-or-equal"
  | "greater-than"
  | "greater-than-or-equal"
  | "not-equal"
  | "contains"
  | "starts-with"
  | "ends-with"
  | "in"
  | "not-in";

export type QueryPredicateState =
  | {
      readonly kind: "comparison";
      readonly column: QueryColumnState;
      readonly operator: QueryComparisonOperator;
      readonly parameter?: string;
      /** A fixed value instead of a parameter (only with `equal` or `not-equal`). */
      readonly constant?: string | number | boolean;
    }
  | {
      readonly kind: "null";
      readonly column: QueryColumnState;
      readonly isNull: boolean;
    }
  | {
      readonly kind: "all" | "any";
      readonly items: readonly QueryPredicateState[];
    }
  | { readonly kind: "not"; readonly item: QueryPredicateState };

export interface QueryOrderState {
  readonly column: QueryColumnState;
  readonly direction: "asc" | "desc";
}

export type QuerySelectionState =
  | {
      readonly kind: "expression";
      readonly rule: DeclarationRef<"expression">;
      readonly value: DeclarationRef<"schema" | PropertyDeclarationKind>;
    }
  | { readonly kind: "field"; readonly column: QueryColumnState }
  | {
      readonly kind: "related";
      readonly path: readonly QueryRelationState[];
      readonly select: Readonly<Record<string, QuerySelectionState>>;
      readonly order: readonly QueryOrderState[];
    }
  | {
      readonly kind: "count";
      readonly path: readonly QueryRelationState[];
      readonly value: DeclarationRef<PropertyDeclarationKind>;
      readonly where: readonly QueryPredicateState[];
    }
  | {
      readonly kind: "aggregate";
      readonly function: "sum" | "min" | "max" | "average";
      readonly path: readonly QueryRelationState[];
      readonly field: SchemaFieldRefState;
      readonly value: DeclarationRef<PropertyDeclarationKind>;
      readonly where: readonly QueryPredicateState[];
    }
  | {
      readonly kind: "exists";
      readonly path: readonly QueryRelationState[];
      readonly value: DeclarationRef<PropertyDeclarationKind>;
      readonly where: readonly QueryPredicateState[];
    };

export interface QueryDynamicInputState {
  readonly parameter: string;
  readonly fields: readonly SchemaFieldRefState[];
}

export interface ReadQueryState {
  readonly kind: "query";
  readonly identity: symbol;
  readonly origin?: AuthorSourceLocation;
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly root: DeclarationRef<"schema">;
  readonly inputSchema?: DeclarationRef<"schema">;
  readonly parameters: Readonly<
    Record<
      string,
      {
        readonly value: DeclarationRef<PropertyDeclarationKind>;
        readonly optional: boolean;
        readonly absent?: "skip" | "empty" | "require";
        /** A list of the property, the value `in` and `not-in` compare with. */
        readonly array?: true;
      }
    >
  >;
  readonly where: readonly QueryPredicateState[];
  readonly rules?: readonly DeclarationRef<"expression">[];
  readonly select: Readonly<Record<string, QuerySelectionState>>;
  readonly cardinality: "many" | "zero-or-one";
  readonly includeDeleted?: true;
  readonly order: readonly QueryOrderState[];
  readonly page?: {
    readonly limit: string;
    readonly offset: string;
    readonly maxLimit: number;
    readonly defaultLimit?: number;
  };
  /** Paging by page number, counted from 1. */
  readonly pages?: {
    readonly page: string;
    readonly size: string;
    readonly maxSize: number;
    readonly defaultSize?: number;
  };
  /** The most rows an unpaged read of many rows returns. */
  readonly most?: number;
  /** What a caller may sort, search and select by at request time. */
  readonly dynamic?: {
    readonly sort?: QueryDynamicInputState;
    readonly search?: QueryDynamicInputState;
    readonly select?: QueryDynamicInputState;
  };
  readonly fullText?: {
    readonly parameter: string;
    readonly fields: readonly SchemaFieldRefState[];
    readonly facets: Readonly<Record<string, SchemaFieldRefState>>;
    readonly sort?: string;
    readonly orders: Readonly<Record<string, QueryOrderState | "relevance">>;
  };
  /** Keyset paging: rows after an opaque cursor, in the declared order. */
  readonly keyset?: {
    readonly limit: string;
    readonly after: string;
    readonly maxLimit: number;
    readonly defaultLimit?: number;
  };
}

export type QueryState =
  | ReadQueryState
  | import("./transactions").TransactionQueryState;
