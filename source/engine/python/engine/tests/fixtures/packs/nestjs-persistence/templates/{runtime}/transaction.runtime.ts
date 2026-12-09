import type { ValidateFunction } from "ajv";
import Ajv from "ajv/dist/2020.js";
import { PersistenceFailure, evaluate, json } from "./values.runtime";
import type {
  Json,
  Row,
  Plan,
  TrustedContext,
  Rule,
  Failure,
  OperationEffect,
} from "./persistence.types";
export interface SavepointScope {
  savepoint?(name: string): Promise<void>;
  rollbackToSavepoint?(name: string): Promise<void>;
  releaseSavepoint?(name: string): Promise<void>;
}
export interface TransactionValue {
  kind: "input" | "step" | "policy" | "literal" | "object";
  path: string[];
  step?: string | null;
  policy?: { $ref: string } | null;
  name?: string | null;
  value?: Json;
  fields: { [key: string]: TransactionValue };
}
export interface TransactionDefinition {
  name: string;
  kind: "call" | "evaluate" | "require" | "branch" | "savepoint";
  operation?: { $ref: string } | null;
  rule?: { $ref: string } | null;
  failure?: { $ref: string } | null;
  output?: { $ref: string } | null;
  steps: TransactionDefinition[];
  otherwise: TransactionDefinition[];
  input: TransactionValue;
  recover: { $ref: string }[];
}
export interface TransactionStep {
  definition: TransactionDefinition;
  operation?: Plan | null;
  input_schema: object;
  output_schema: object;
  rule?: Rule | null;
  failure?: Failure | null;
  steps: TransactionStep[];
  otherwise: TransactionStep[];
}
export interface TransactionPlan {
  store: string;
  isolation?:
    "read-committed" | "repeatable-read" | "serializable" | "snapshot" | null;
  read_only: boolean;
  steps: TransactionStep[];
  result: TransactionValue;
  input_schema: object;
  output_schema: object;
}
const ajv = new Ajv({ strict: false, strictNumbers: true, allErrors: true });
const validators = new Map<string, ValidateFunction<Json>>();
export function validate(schema: object, value: Json): Json {
  const key = JSON.stringify(schema);
  let check = validators.get(key);
  if (!check) {
    check = ajv.compile<Json>(schema);
    validators.set(key, check);
  }
  if (!check(value))
    throw new PersistenceFailure({
      code: "validation_error",
      message: "Transaction value violates its declared output/input",
      status: 422,
    });
  return value;
}
function object(value: Json): Row {
  if (value === null || typeof value !== "object" || Array.isArray(value))
    throw new Error("Transaction binding expected an object");
  return value;
}
function resolveValue(
  source: TransactionValue,
  input: Row,
  values: ReadonlyMap<string, Json>,
  context: TrustedContext,
): Json | undefined {
  let result: Json | undefined;
  switch (source.kind) {
    case "input":
      result = input;
      break;
    case "step":
      result = source.step == null ? undefined : values.get(source.step);
      break;
    case "policy":
      result =
        source.policy == null || source.name == null
          ? undefined
          : context.policies.get(source.policy.$ref)?.[source.name];
      break;
    case "literal":
      return source.value ?? null;
    case "object": {
      const fields: Row = Object.create(null);
      for (const [name, value] of Object.entries(source.fields)) {
        const resolved = resolveValue(value, input, values, context);
        if (resolved !== undefined) fields[name] = resolved;
      }
      return fields;
    }
  }
  if (result === undefined)
    throw new Error("Transaction source is unavailable");
  for (const segment of source.path) {
    if (Array.isArray(result)) {
      if (!/^\d+$/.test(segment) || result[Number(segment)] === undefined)
        return undefined;
      result = result[Number(segment)]!;
    } else {
      const fields = object(result);
      if (!Object.hasOwn(fields, segment)) return undefined;
      result = fields[segment]!;
    }
  }
  return result;
}
export function transactionValue(
  source: TransactionValue,
  input: Row,
  values: ReadonlyMap<string, Json>,
  context: TrustedContext,
): Json {
  const result = resolveValue(source, input, values, context);
  if (result === undefined) throw new Error("Transaction value is unavailable");
  return result;
}
export async function executeTransaction(
  plan: TransactionPlan,
  input: Row,
  context: TrustedContext,
  connection: SavepointScope,
  effects: OperationEffect[],
  invoke: (plan: Plan, input: Row) => Promise<Json>,
): Promise<Json> {
  validate(plan.input_schema, input);
  const values = new Map<string, Json>();
  let savepoint = 0;
  async function steps(
    items: TransactionStep[],
    scope: Map<string, Json>,
  ): Promise<void> {
    for (const item of items) {
      const definition = item.definition;
      const args = transactionValue(definition.input, input, scope, context);
      if (definition.kind === "call") {
        if (
          !item.operation ||
          (item.operation.store ?? null) !== (plan.store ?? null)
        )
          throw new Error("Transaction call store mismatch");
        const parameters = object(validate(item.input_schema, args));
        const result = validate(
          item.output_schema,
          await invoke(item.operation, parameters),
        );
        scope.set(definition.name, result);
        effects.push({
          operation: item.operation.operation,
          input: parameters,
          result,
          invalidates: item.operation.invalidates,
        });
      } else if (definition.kind === "savepoint") {
        const name = `dryv_sp_${savepoint++}`,
          count = effects.length;
        if (
          !connection.savepoint ||
          !connection.rollbackToSavepoint ||
          !connection.releaseSavepoint
        )
          throw new Error(
            "Selected transaction participant does not support savepoints",
          );
        await connection.savepoint(name);
        try {
          await steps(item.steps, new Map(scope));
          await connection.releaseSavepoint(name);
        } catch (error) {
          await connection.rollbackToSavepoint(name);
          effects.splice(count);
          await connection.releaseSavepoint(name);
          if (
            !(error instanceof PersistenceFailure) ||
            !definition.recover.some((ref) => ref.$ref === error.failure.ref)
          )
            throw error;
        }
      } else {
        if (!item.rule) throw new Error("Transaction expression missing");
        const result = evaluate(item.rule, object(args), {});
        if (result === undefined)
          throw new Error("Transaction expression returned no value");
        if (definition.kind === "evaluate")
          scope.set(
            definition.name,
            validate(item.output_schema, json(result)),
          );
        else if (definition.kind === "require") {
          if (result !== true) {
            if (!item.failure) throw new Error("Transaction failure missing");
            throw new PersistenceFailure(item.failure);
          }
        } else {
          if (typeof result !== "boolean")
            throw new Error("Transaction branch requires boolean");
          await steps(result ? item.steps : item.otherwise, new Map(scope));
        }
      }
    }
  }
  await steps(plan.steps, values);
  return validate(
    plan.output_schema,
    transactionValue(plan.result, input, values, context),
  );
}
