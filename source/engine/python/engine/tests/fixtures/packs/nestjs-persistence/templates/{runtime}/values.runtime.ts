import { randomUUID } from "node:crypto";
import type {
  Json,
  Row,
  Source,
  Rule,
  Check,
  Field,
  Failure,
  TrustedContext,
} from "./persistence.types";
export class PersistenceFailure extends Error {
  constructor(
    readonly failure: Failure,
    readonly sqlstate: string | null = null,
    cause?: unknown,
  ) {
    super(failure.message, { cause });
  }
}
export const invalid = (message: string): never => {
  throw new PersistenceFailure({
    code: "validation_error",
    message,
    status: 422,
  });
};
export const deny = (): never => {
  throw new PersistenceFailure({
    code: "forbidden",
    message: "Required trusted context is absent.",
    status: 403,
  });
};
export function json(value: unknown): Json {
  if (value === null || typeof value === "string" || typeof value === "boolean")
    return value;
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (value instanceof Date) return value.toISOString();
  if (Array.isArray(value)) return value.map(json);
  if (
    typeof value === "object" &&
    (Object.getPrototypeOf(value) === Object.prototype ||
      Object.getPrototypeOf(value) === null)
  ) {
    const result: Row = Object.create(null);
    for (const [key, item] of Object.entries(value)) result[key] = json(item);
    return result;
  }
  return invalid("Expected a finite JSON value.");
}
export function row(value: Json): Row {
  if (value === null || typeof value !== "object" || Array.isArray(value))
    return invalid("Expected an object.");
  return value;
}
export function source(
  value: Source,
  input: Row,
  context: TrustedContext,
): Json | undefined {
  switch (value.kind) {
    case "input":
      return input[value.name];
    case "policy": {
      const result = context.policies.get(value.policy)?.[value.name];
      if (result === undefined) return deny();
      return result;
    }
    case "literal":
      return value.value;
    case "uuid":
      return randomUUID();
    case "now":
      return new Date().toISOString();
    case "default":
      return undefined;
    default:
      throw new Error(`Unsupported canonical source ${value.kind}`);
  }
}
export function equal(
  left: Json | undefined,
  right: Json | undefined,
): boolean {
  return stable(left ?? null) === stable(right ?? null);
}
export function evaluate(
  rule: Rule,
  input: Row,
  record: Row,
): Json | undefined {
  const args = rule.children.map((child) => evaluate(child, input, record));
  if (rule.kind === "literal") return rule.value ?? null;
  if (rule.kind === "now") return new Date().toISOString();
  if (rule.kind === "context") {
    let value: Json | undefined =
      rule.context === "input"
        ? input
        : rule.context === "record" || rule.context === "schema"
          ? record
          : input[rule.context];
    for (const key of rule.path)
      value =
        value === null || typeof value !== "object" || Array.isArray(value)
          ? undefined
          : value[key];
    return value;
  }
  if (rule.kind === "not") return args[0] !== true;
  if (rule.kind === "logical")
    return rule.operator === "and"
      ? args.every((value) => value === true)
      : args.some((value) => value === true);
  const a = args[0],
    b = args[1];
  switch (rule.operator) {
    case "equal":
      return equal(a, b);
    case "not-equal":
      return !equal(a, b);
    case "less-than":
      return (
        a != null &&
        b != null &&
        typeof a === typeof b &&
        (typeof a === "string" && typeof b === "string"
          ? a < b
          : typeof a === "number" && typeof b === "number" && a < b)
      );
    case "less-than-or-equal":
      return (
        equal(a, b) ||
        evaluate({ ...rule, operator: "less-than" }, input, record) === true
      );
    case "greater-than":
      return evaluate(
        {
          ...rule,
          children: [...rule.children].reverse(),
          operator: "less-than",
        },
        input,
        record,
      );
    case "greater-than-or-equal":
      return (
        equal(a, b) ||
        evaluate({ ...rule, operator: "greater-than" }, input, record) === true
      );
    case "add":
    case "subtract":
    case "multiply":
    case "divide": {
      if (
        !args.every(
          (value) => typeof value === "number" && Number.isFinite(value),
        )
      )
        return invalid("Arithmetic requires finite numbers.");
      return args.slice(1).reduce<Json | undefined>((left, right) => {
        if (typeof left !== "number" || typeof right !== "number")
          return invalid("Invalid arithmetic.");
        const result =
          rule.operator === "add"
            ? left + right
            : rule.operator === "subtract"
              ? left - right
              : rule.operator === "multiply"
                ? left * right
                : left / right;
        return Number.isFinite(result)
          ? result
          : invalid("Invalid arithmetic result.");
      }, args[0]);
    }
    default:
      throw new Error(`Unsupported rule ${rule.kind}/${rule.operator}`);
  }
}
export function checks(items: Check[], input: Row, record: Row): void {
  for (const item of items)
    if (evaluate(item.rule, input, record) !== true)
      throw new PersistenceFailure(item.failure);
}
export function validate(field: Field, value: Json | undefined): void {
  if (value === undefined) {
    if (!field.optional && field.default == null)
      invalid(`Missing ${field.name}`);
    return;
  }
  if (value === null) {
    if (!field.nullable) invalid(`Null ${field.name}`);
    return;
  }
  if (field.array) {
    if (!Array.isArray(value)) return invalid(`Expected array ${field.name}`);
    if (
      (field.min_items != null && value.length < field.min_items) ||
      (field.max_items != null && value.length > field.max_items)
    )
      invalid(`Array bounds ${field.name}`);
    for (const item of value) validate({ ...field, array: false }, item);
    return;
  }
  if (
    field.scalar === "integer" &&
    (typeof value !== "number" || !Number.isSafeInteger(value))
  )
    invalid(`Expected safe integer ${field.name}`);
  if (
    (field.scalar === "float" || field.scalar === "decimal") &&
    typeof value !== "number"
  )
    invalid(`Expected number ${field.name}`);
  if (field.scalar === "boolean" && typeof value !== "boolean")
    invalid(`Expected boolean ${field.name}`);
  if (["string", "uuid", "date", "instant"].includes(field.scalar)) {
    if (typeof value !== "string")
      return invalid(`Expected string ${field.name}`);
    if (
      (field.min_length != null && [...value].length < field.min_length) ||
      (field.max_length != null && [...value].length > field.max_length)
    )
      invalid(`String bounds ${field.name}`);
    if (field.patterns.some((pattern) => !new RegExp(pattern).test(value)))
      invalid(`Pattern ${field.name}`);
    if (
      field.scalar === "uuid" &&
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        value,
      )
    )
      invalid(`UUID ${field.name}`);
    if (
      field.scalar === "date" &&
      (!/^\d{4}-\d{2}-\d{2}$/.test(value) ||
        !Number.isFinite(Date.parse(value)) ||
        new Date(value).toISOString().slice(0, 10) !== value)
    )
      invalid(`Date ${field.name}`);
    if (
      field.scalar === "instant" &&
      (!/(Z|[+-]\d{2}:\d{2})$/.test(value) ||
        !Number.isFinite(Date.parse(value)))
    )
      invalid(`Instant ${field.name}`);
  }
  if (
    typeof value === "number" &&
    ((field.minimum != null && value < field.minimum) ||
      (field.maximum != null && value > field.maximum) ||
      (field.multiple_of != null &&
        Math.abs(
          value / field.multiple_of - Math.round(value / field.multiple_of),
        ) > 1e-9))
  )
    invalid(`Number bounds ${field.name}`);
  if (field.values.length && !field.values.some((item) => equal(item, value)))
    invalid(`Enum ${field.name}`);
}
export function stable(value: Json): string {
  if (Array.isArray(value)) return "[" + value.map(stable).join(",") + "]";
  if (value !== null && typeof value === "object")
    return (
      "{" +
      Object.keys(value)
        .sort()
        .map((key) => JSON.stringify(key) + ":" + stable(value[key] ?? null))
        .join(",") +
      "}"
    );
  return JSON.stringify(value);
}

export function changeInput(
  bindings: { [key: string]: import("./persistence.types").ChangeBinding },
  previous: Row | null,
  current: Row | null,
  identity: string,
): Row {
  const result: Row = Object.create(null);
  for (const [key, binding] of Object.entries(bindings)) {
    let value: Json | undefined =
      binding.source === "change-id"
        ? identity
        : binding.source === "current"
          ? current
          : previous;
    for (const part of binding.path) {
      if (value === null || typeof value !== "object" || Array.isArray(value))
        throw new Error("Change binding cannot dereference this value");
      value = value[part];
    }
    if (value !== undefined) result[key] = value;
  }
  return result;
}
