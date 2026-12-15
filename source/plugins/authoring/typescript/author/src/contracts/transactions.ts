import type {
  CanonicalValue,
  DeclarationRef,
  PropertyDeclarationKind,
} from "./foundation";
export interface TransactionValueState {
  kind: "input" | "step" | "policy" | "literal" | "object";
  path?: readonly string[];
  step?: string;
  policy?: DeclarationRef<"policy">;
  name?: string;
  value?: CanonicalValue;
  fields?: Readonly<Record<string, TransactionValueState>>;
}
export interface TransactionFieldState {
  field: string;
  value: TransactionValueState;
}
export interface TransactionStepState {
  name: string;
  kind:
    | "call"
    | "evaluate"
    | "require"
    | "branch"
    | "savepoint"
    | "get"
    | "create"
    | "update"
    | "delete"
    | "emit";
  target?: DeclarationRef<"schema">;
  select?: readonly TransactionFieldState[];
  set?: readonly TransactionFieldState[];
  scope?: import("./behavior").OperationScopeState;
  event?: DeclarationRef<"event">;
  operation?: DeclarationRef<"operation">;
  rule?: DeclarationRef<"expression">;
  failure?: DeclarationRef<"failure">;
  output?: DeclarationRef<"schema" | PropertyDeclarationKind>;
  input: TransactionValueState;
  steps?: readonly TransactionStepState[];
  otherwise?: readonly TransactionStepState[];
  recover?: readonly DeclarationRef<"failure">[];
}
export interface TransactionQueryState {
  origin?: import("./foundation").AuthorSourceLocation;
  kind: "query";
  transaction: true;
  identity: symbol;
  group?: DeclarationRef<"group">;
  feature?: DeclarationRef<"feature">;
  store: string;
  isolation?:
    | "read-committed"
    | "repeatable-read"
    | "serializable"
    | "snapshot";
  readOnly: boolean;
  inputSchema: DeclarationRef<"schema">;
  outputSchema: DeclarationRef<"schema">;
  steps: readonly TransactionStepState[];
  result: TransactionValueState;
}
