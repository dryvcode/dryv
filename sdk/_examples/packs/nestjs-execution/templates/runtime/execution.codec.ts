import Ajv from "ajv/dist/2020.js";
import type { ValidateFunction } from "ajv";
import { createHash } from "node:crypto";
import type {
  Document,
  ExecutionPlan,
  Json,
  ValueSchema,
} from "./execution.types";
export function canonical(value: Json): string {
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (value !== null && typeof value === "object")
    return (
      "{" +
      Object.keys(value)
        .sort()
        .map((key) => JSON.stringify(key) + ":" + canonical(value[key] ?? null))
        .join(",") +
      "}"
    );
  return JSON.stringify(value);
}
export function identity(...parts: string[]): string {
  return createHash("sha256").update(JSON.stringify(parts)).digest("hex");
}
export class ExecutionContractError extends Error {}
export class ExecutionCodec {
  private readonly ajv = new Ajv({
    strict: false,
    strictNumbers: true,
    allErrors: true,
  });
  private readonly planValidator: ValidateFunction<ExecutionPlan>;
  private readonly recordValidator: ValidateFunction<Document>;
  private readonly values = new Map<string, ValidateFunction<Json>>();
  constructor(planSchema: object, recordSchema: object) {
    this.planValidator = this.ajv.compile<ExecutionPlan>(planSchema);
    this.recordValidator = this.ajv.compile<Document>(recordSchema);
  }
  plan(digest: string, document: string): ExecutionPlan {
    if (createHash("sha256").update(document).digest("hex") !== digest)
      throw new Error("Execution plan digest mismatch");
    const raw: unknown = JSON.parse(document);
    if (!this.planValidator(raw))
      throw new Error(
        "Invalid canonical execution plan: " +
          this.ajv.errorsText(this.planValidator.errors),
      );
    return raw;
  }
  record(raw: unknown): Document {
    if (!this.recordValidator(raw))
      throw new Error(
        "Invalid durable record: " +
          this.ajv.errorsText(this.recordValidator.errors),
      );
    return raw;
  }
  value(schema: ValueSchema, raw: unknown): Json {
    const key = JSON.stringify(schema);
    let validator = this.values.get(key);
    if (!validator) {
      validator = this.ajv.compile<Json>(schema);
      this.values.set(key, validator);
    }
    if (!validator(raw))
      throw new ExecutionContractError(
        "Execution value violates its canonical contract: " +
          this.ajv.errorsText(validator.errors),
      );
    return raw;
  }
}
