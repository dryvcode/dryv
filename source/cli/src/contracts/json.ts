export type JsonScalar = string | number | boolean | null;
export type JsonValue = JsonScalar | JsonArray | JsonObject;

function isJsonValue(value: unknown): value is JsonValue {
  if (value === null || typeof value === "string" || typeof value === "boolean")
    return true;
  if (typeof value === "number") return Number.isFinite(value);
  return value instanceof JsonArray || value instanceof JsonObject;
}

export class JsonArray {
  readonly items: readonly JsonValue[];

  constructor(items: readonly JsonValue[] = []) {
    if (!Array.isArray(items) || items.some((item) => !isJsonValue(item))) {
      throw new TypeError("JsonArray items must be typed JSON values");
    }
    this.items = Object.freeze([...items]);
    Object.freeze(this);
  }
}

export class JsonField {
  readonly name: string;
  readonly value: JsonValue;

  constructor(name: string, value: JsonValue) {
    if (typeof name !== "string") {
      throw new TypeError("JsonField name must be a string");
    }
    if (!isJsonValue(value)) {
      throw new TypeError("JsonField value must be a typed JSON value");
    }
    this.name = name;
    this.value = value;
    Object.freeze(this);
  }
}

export class JsonObject {
  readonly fields: readonly JsonField[];

  constructor(fields: readonly JsonField[] = []) {
    if (
      !Array.isArray(fields) ||
      fields.some((field) => !(field instanceof JsonField))
    ) {
      throw new TypeError("JsonObject fields must be JsonField values");
    }
    const names = fields.map((field) => field.name);
    if (new Set(names).size !== names.length) {
      throw new TypeError("JsonObject field names must be unique");
    }
    this.fields = Object.freeze([...fields]);
    Object.freeze(this);
  }
}
