// Generated presentation contracts. Domain types live in the generated client SDKs.
export interface FieldSpec { name: string; label: string; kind: string; required: boolean; nullable: boolean; array: boolean; schema?: string; options?: string[]; minLength?: number; maxLength?: number; format?: string }
export interface SchemaSpec { id: string; name: string; examples: Record<string, unknown>[]; fields: FieldSpec[] }
export interface InputSpec { name: string; location: string; schema?: string }
export interface OperationSpec { id: string; name: string; method: string; path: string; role: string; inputs: InputSpec[]; output: string | null }
export interface PartSpec { kind: string; operation: string; port?: string }
export interface ViewSpec { id: string; name: string; key: string; role: string; parts: PartSpec[] }
export interface ThemeSpec { brand: string; primary: string; copy: Record<string, Record<string, string>> }
export type Scenario = "populated" | "empty" | "slow" | "error";
export function errorsFor(schema: SchemaSpec, value: Record<string, unknown>): Record<string, string> {
  const errors: Record<string,string> = {};
  for (const field of schema.fields) {
    const v = value[field.name];
    if (v === undefined || v === null || v === "") { if (field.required) errors[field.name] = "required"; continue; }
    if (typeof v !== "string" || (field.minLength !== undefined && v.length < field.minLength) || (field.maxLength !== undefined && v.length > field.maxLength) || (field.options && !field.options.includes(v))) errors[field.name] = "invalid";
  }
  return errors;
}
export function previewResult(op: OperationSpec, schemas: Record<string,SchemaSpec>, path: string, body: Record<string,unknown> | undefined, scenario: Scenario): {status: number; data: unknown} {
  if (scenario === "error") return { status: 503, data: { message: "Preview unavailable" } };
  const input = op.inputs.find(i => i.location === "body");
  if (input?.schema) {
    const value = body ?? {};
    const errors = errorsFor(schemas[input.schema]!, value);
    return Object.keys(errors).length ? {status:400,data:{message:"Invalid input",errors}} : {status:200,data:value};
  }
  const output = op.output ? schemas[op.output] : undefined;
  if (!output) return {status:501,data:{message:"No output contract"}};
  if (op.role === "detail") {
    const id = decodeURIComponent(path.split("/").at(-1) ?? "");
    const record = output.examples.find(e => String(e.id) === id);
    return record ? {status:200,data:record} : {status:404,data:{message:"Not found"}};
  }
  const result = structuredClone(output.examples[0] ?? {});
  if (scenario === "empty") for (const f of output.fields) if(f.array) result[f.name]=[];
  return {status:200,data:result};
}
