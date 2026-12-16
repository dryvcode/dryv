import { createHash } from "node:crypto";
import type { Plan, Row, Rule, Source, Field, Json } from "./persistence.types";
import type { TransactionValue, TransactionStep } from "./transaction.runtime";
import type { StoredRoutine } from "./objects.runtime";
import { Sql } from "./persistence.runtime";
import { json, row } from "./values.runtime";
const identifier = (value: string): string =>
  '"' + value.replaceAll('"', '""') + '"';
const text = (value: string): string =>
  "E'" + value.replaceAll("\\", "\\\\").replaceAll("'", "''") + "'";
const literal = (value: Json): string =>
  text(JSON.stringify(value)) + "::jsonb";
function nativeType(field: Field): string {
  switch (field.scalar) {
    case "uuid":
      return "uuid";
    case "integer":
      return "bigint";
    case "float":
      return "double precision";
    case "decimal":
      return "numeric";
    case "boolean":
      return "boolean";
    case "date":
      return "date";
    case "instant":
      return "timestamptz";
    case "string":
      return "text";
    case "json":
    case "schema":
      return "jsonb";
    default:
      throw new Error(`Unsupported native field ${field.scalar}`);
  }
}
function valueCast(expression: string, field: Field): string {
  return field.array || field.scalar === "json" || field.scalar === "schema"
    ? expression
    : `(${expression} #>> '{}')::${nativeType(field)}`;
}
function ruleSql(rule: Rule, input: string, record: string): string {
  if (rule.kind === "literal") return literal(rule.value ?? null);
  if (rule.kind === "now") return "to_jsonb(transaction_timestamp())";
  if (rule.kind === "context") {
    const base =
      rule.context === "record" || rule.context === "schema"
        ? record
        : rule.context === "input"
          ? input
          : `${input}->${text(rule.context)}`;
    return rule.path.reduce((expr, key) => `(${expr})->${text(key)}`, base);
  }
  const args = rule.children.map((child) => ruleSql(child, input, record));
  if (rule.kind === "not")
    return `to_jsonb(NOT COALESCE((${args[0]} #>> '{}')::boolean,FALSE))`;
  if (rule.kind === "logical")
    return `to_jsonb(${args.map((expr) => `COALESCE((${expr} #>> '{}')::boolean,FALSE)`).join(rule.operator === "and" ? " AND " : " OR ")})`;
  const operator: { [key: string]: string } = {
    equal: "IS NOT DISTINCT FROM",
    "not-equal": "IS DISTINCT FROM",
    "less-than": "<",
    "less-than-or-equal": "<=",
    "greater-than": ">",
    "greater-than-or-equal": ">=",
    add: "+ ",
    subtract: "-",
    multiply: "*",
    divide: "/",
  };
  if (!operator[rule.operator])
    throw new Error(`Unsupported native rule ${rule.operator}`);
  if (rule.kind === "arithmetic")
    return `to_jsonb(${args.map((expr) => `(${expr} #>> '{}')::numeric`).join(operator[rule.operator])})`;
  if (rule.operator === "equal" || rule.operator === "not-equal")
    return `to_jsonb(COALESCE(${args[0]},'null'::jsonb) ${operator[rule.operator]} COALESCE(${args[1]},'null'::jsonb))`;
  return `to_jsonb(COALESCE(${args[0]} IS NOT NULL AND ${args[1]} IS NOT NULL AND ${args[0]}<>'null'::jsonb AND ${args[1]}<>'null'::jsonb AND jsonb_typeof(${args[0]})=jsonb_typeof(${args[1]}) AND ${args[0]} ${operator[rule.operator]} ${args[1]},FALSE))`;
}
function sourceSql(source: Source, input: string): string {
  switch (source.kind) {
    case "input":
      return `${input}->${text(source.name)}`;
    case "policy":
      return `p_trusted->'policies'->${text(source.policy)}->${text(source.name)}`;
    case "literal":
      return literal(source.value ?? null);
    case "uuid":
      return "to_jsonb(gen_random_uuid()::text)";
    case "now":
      return "to_jsonb(transaction_timestamp())";
    default:
      throw new Error(
        `Native assignment requires explicit supported source: ${source.kind}`,
      );
  }
}
class NativeSql extends Sql {
  constructor(
    plan: Plan,
    readonly input: string,
    snake: boolean,
  ) {
    super(plan, {}, snake);
  }
  override predicates(
    root: string,
    alias: string,
    items: import("./persistence.types").Predicate[],
  ): string[] {
    return items.map((item) => {
      const column = this.column(root, alias, item.column);
      if (item.operator === "null")
        return `${column} IS ${item.is_null ? "" : "NOT "}NULL`;
      const binding = this.plan.read?.parameters.find(
        (value) => value.name === item.parameter,
      );
      if (!binding)
        throw new Error(`Native read missing parameter ${item.parameter}`);
      const field = this.schema(root).fields.find(
        (value) => value.name === item.column.field,
      );
      if (!field) throw new Error("Native predicate field missing");
      const value = valueCast(sourceSql(binding.source, this.input), field);
      const op: { [key: string]: string } = {
        equal: "IS NOT DISTINCT FROM",
        "less-than": "<",
        "less-than-or-equal": "<=",
        "greater-than": ">",
        "greater-than-or-equal": ">=",
      };
      const condition =
        item.operator === "starts-with"
          ? `starts_with(${column},${value})`
          : `${column} ${
              op[item.operator] ??
              (() => {
                throw new Error("Unsupported native predicate");
              })()
            } ${value}`;
      return binding.optional
        ? `(${sourceSql(binding.source, this.input)} IS NULL OR ${condition})`
        : condition;
    });
  }
}
function bindingSql(
  binding: TransactionValue,
  input: string,
  steps: ReadonlyMap<string, string>,
): string {
  let base: string;
  if (binding.kind === "literal") return literal(binding.value ?? null);
  if (binding.kind === "object")
    return (
      Object.entries(binding.fields)
        .map(([key, value]) => {
          const expression = bindingSql(value, input, steps);
          return `(CASE WHEN ${expression} IS NULL THEN '{}'::jsonb ELSE jsonb_build_object(${text(key)},${expression}) END)`;
        })
        .join(" || ") || "'{}'::jsonb"
    );
  if (binding.kind === "input") base = input;
  else if (binding.kind === "step") {
    const step = binding.step == null ? undefined : steps.get(binding.step);
    if (!step) throw new Error("Unavailable native step");
    base = step;
  } else {
    if (!binding.policy || binding.name == null)
      throw new Error("Missing policy binding");
    base = `p_trusted->'policies'->${text(binding.policy.$ref)}->${text(binding.name)}`;
  }
  return binding.path.reduce(
    (expression, key) => `(${expression})->${text(key)}`,
    base,
  );
}
/** Compile canonical execution plans into PL/pgSQL; no independent business rules live here. */
export function compileRoutine(routine: StoredRoutine, snake = true): string {
  const declarations: string[] = [];
  let sequence = 0;
  const variable = (): string => {
    const name = "v" + sequence++;
    declarations.push(`${name} jsonb`);
    return name;
  };
  const failure = (code: string): string =>
    `RAISE EXCEPTION USING ERRCODE='P0001',MESSAGE=${text(code)};`;
  const assert = (expression: string, code: string): string =>
    `IF NOT COALESCE((${expression} #>> '{}')::boolean,FALSE) THEN ${failure(code)} END IF;`;
  function operation(plan: Plan, input: string, output: string): string {
    if (
      plan.hooks?.some((hook) => hook.definition.coverage === "managed-writes")
    )
      throw new Error("Native managed-write hook lowering is unavailable");
    if (
      plan.required_runtime_features.some(
        (feature) => !["retry", "idempotency"].includes(feature),
      )
    )
      throw new Error(
        "Native routines require explicit outbox/audit implementations for emitted effects",
      );

    let body = `PERFORM "_dryv"."validate_value"(${text(JSON.stringify({ type: "object", properties: Object.fromEntries(plan.input_fields.map((field) => [field.name, fieldSchema(field)])), required: plan.input_fields.filter((field) => !field.optional).map((field) => field.name), additionalProperties: false }))}::jsonb,${input});\n`;
    if (plan.authenticated)
      body += `IF p_trusted->>'principal' IS NULL THEN ${failure("forbidden")} END IF;\n`;
    for (const policy of plan.policies)
      body += `IF NOT COALESCE((p_trusted->'policies') ? ${text(policy)},FALSE) THEN ${failure("forbidden")} END IF;\n`;
    for (const check of plan.checks)
      body +=
        assert(ruleSql(check.rule, input, "'{}'::jsonb"), check.failure.code) +
        "\n";
    if (plan.custom) {
      if (!plan.native)
        throw new Error(
          "Custom native operation requires a compatible native binding",
        );
      const name =
        identifier(plan.native.namespace) + "." + identifier(plan.native.name);
      body +=
        plan.native.kind === "function"
          ? `${output}:=${name}(${input},p_trusted);\n`
          : `CALL ${name}(${input},p_trusted,${output});\n`;
      body += `PERFORM "_dryv"."validate_value"(${text(JSON.stringify(plan.custom.output_schema))}::jsonb,${output});\n`;
      for (const invalidated of plan.invalidates)
        body += `INSERT INTO "_dryv"."invalidations"(operation) VALUES(${text(invalidated)});\n`;
      return body;
    }
    if (plan.atomic) {
      const values = new Map<string, string>();
      body += steps(plan.atomic.steps, input, values);
      body += `${output}:=${bindingSql(plan.atomic.result, input, values)};\nPERFORM "_dryv"."validate_value"(${text(JSON.stringify(plan.atomic.output_schema))}::jsonb,${output});\n`;
      for (const invalidated of plan.invalidates)
        body += `INSERT INTO "_dryv"."invalidations"(operation) VALUES (${text(invalidated)});\n`;
      return body;
    }
    const sql = new NativeSql(plan, input, snake),
      root = plan.read?.root ?? plan.write?.root;
    if (!root) throw new Error("Native operation has no database body");
    const alias = sql.alias();
    const scopes = plan.scope.map((scope) => {
      const field = sql
        .schema(root)
        .fields.find((item) => item.name === scope.field);
      if (!field) throw new Error("Missing native scope field");
      const expression = `p_trusted->'policies'->${text(scope.policy)}->${text(scope.name)}`;
      body += `IF ${expression} IS NULL THEN ${failure("forbidden")} END IF;\n`;
      return `${sql.field(root, scope.field, alias)} IS NOT DISTINCT FROM ${valueCast(expression, field)}`;
    });
    if (plan.read) {
      const read = plan.read;
      if (read.page || read.envelope)
        throw new Error("Native paginated reads require explicit lowering");
      const where = [
        ...scopes,
        ...sql.predicates(root, alias, read.where),
        ...sql.rules(root, alias, read.rules ?? []),
      ];
      const query = `SELECT ${sql.shape(root, alias, read.select)} AS value FROM ${sql.table(root)} ${alias}${where.length ? " WHERE " + where.join(" AND ") : ""}${sql.ordering(root, alias, read.order)}`;
      if (read.many)
        body += `SELECT COALESCE(jsonb_agg(q.value),'[]'::jsonb) INTO ${output} FROM (${query}) q;\n`;
      else {
        const rows = variable();
        body += `SELECT COALESCE(jsonb_agg(q.value),'[]'::jsonb) INTO ${rows} FROM (${query} LIMIT 2) q;\nIF jsonb_array_length(${rows})>1 THEN ${failure("multiple_results")} END IF;\n`;
        if (read.missing)
          body += `IF jsonb_array_length(${rows})=0 THEN ${failure(read.missing.code)} END IF;\n`;
        body += `${output}:=COALESCE(${rows}->0,'null'::jsonb);\n`;
      }
      for (const invalidated of plan.invalidates)
        body += `INSERT INTO "_dryv"."invalidations"(operation) VALUES (${text(invalidated)});\n`;
      return body;
    }
    const write = plan.write!;
    const schema = sql.schema(root);
    const fields = write.set
      .filter((item) => item.source.kind !== "default")
      .map((item) => {
        const field = schema.fields.find((field) => field.name === item.field);
        if (!field) throw new Error("Missing native assignment field");
        return {
          name: identifier(snake ? field.column_snake : field.column),
          value: valueCast(sourceSql(item.source, input), field),
        };
      });
    const where = [
      ...scopes,
      ...write.select.map((item) => {
        const field = schema.fields.find((field) => field.name === item.field);
        if (!field) throw new Error("Missing native selector field");
        return `${sql.field(root, item.field, alias)} IS NOT DISTINCT FROM ${valueCast(sourceSql(item.source, input), field)}`;
      }),
    ];
    if (write.kind !== "create" && !where.length)
      throw new Error("Native writes require explicit selectors");
    const statement =
      write.kind === "create"
        ? `INSERT INTO ${sql.table(root)} AS ${alias} (${fields.map((field) => field.name).join(",")}) VALUES (${fields.map((field) => field.value).join(",")})`
        : write.kind === "delete"
          ? `DELETE FROM ${sql.table(root)} ${alias} WHERE ${where.join(" AND ")}`
          : `UPDATE ${sql.table(root)} ${alias} SET ${fields.map((field) => `${field.name}=${field.value}`).join(",")} WHERE ${where.join(" AND ")}`;
    const rows = variable();
    body += `WITH changed AS (${statement} RETURNING ${write.returning ? sql.shape(root, alias, write.returning) : "'null'::jsonb"} AS value) SELECT COALESCE(jsonb_agg(value),'[]'::jsonb) INTO ${rows} FROM changed;\nIF jsonb_array_length(${rows})>1 THEN ${failure("multiple_results")} END IF;\n`;
    if (write.missing)
      body += `IF jsonb_array_length(${rows})=0 THEN ${failure(write.missing.code)} END IF;\n`;
    body += `${output}:=COALESCE(${rows}->0,'null'::jsonb);\n`;
    if (write.envelope)
      body += `${output}:=jsonb_build_object(${text(write.envelope)},${output});\n`;
    for (const invalidated of plan.invalidates)
      body += `INSERT INTO "_dryv"."invalidations"(operation) VALUES (${text(invalidated)});\n`;
    return body;
  }
  function steps(
    items: TransactionStep[],
    input: string,
    values: Map<string, string>,
  ): string {
    let body = "";
    for (const item of items) {
      const definition = item.definition,
        args = variable();
      body += `${args}:=${bindingSql(definition.input, input, values)};\n`;
      if (definition.kind === "call") {
        if (!item.operation) throw new Error("Missing native operation");
        const result = variable();
        body += operation(item.operation, args, result);
        body += `PERFORM "_dryv"."validate_value"(${text(JSON.stringify(item.output_schema))}::jsonb,${result});\n`;
        values.set(definition.name, result);
      } else if (definition.kind === "savepoint")
        throw new Error(
          "Native typed savepoint recovery requires failure adapter",
        );
      else {
        if (!item.rule) throw new Error("Missing native expression");
        const expression = ruleSql(item.rule, args, "'{}'::jsonb");
        if (definition.kind === "require") {
          if (!item.failure) throw new Error("Missing typed failure");
          body += assert(expression, item.failure.code) + "\n";
        } else if (definition.kind === "evaluate") {
          const result = variable();
          body += `${result}:=${expression};\nPERFORM "_dryv"."validate_value"(${text(JSON.stringify(item.output_schema))}::jsonb,${result});\n`;
          values.set(definition.name, result);
        } else
          body += `IF COALESCE((${expression} #>> '{}')::boolean,FALSE) THEN\n${steps(item.steps, input, new Map(values))}ELSE\n${steps(item.otherwise, input, new Map(values))}END IF;\n`;
      }
    }
    return body;
  }
  const result = variable(),
    body = operation(routine.operation, "p_input", result);
  const name = identifier(routine.namespace) + "." + identifier(routine.name);
  const head =
    routine.kind === "function"
      ? `FUNCTION ${name}(p_input jsonb,p_trusted jsonb) RETURNS jsonb`
      : `PROCEDURE ${name}(p_input jsonb,p_trusted jsonb,INOUT p_result jsonb)`;
  const delimiter =
    "$dryv_" + createHash("sha256").update(body).digest("hex") + "$";
  return `CREATE OR REPLACE ${head} LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,pg_temp AS ${delimiter}\nDECLARE ${declarations.join("; ")};\nBEGIN\n${body}${routine.kind === "function" ? `RETURN ${result};` : `p_result:=${result};`}\nEND\n${delimiter};\nREVOKE ALL ON ${routine.kind === "function" ? "FUNCTION" : "PROCEDURE"} ${name}(jsonb,jsonb${routine.kind === "procedure" ? ",jsonb" : ""}) FROM PUBLIC;`;
}
function fieldSchema(field: Field): Row {
  const type =
    field.scalar === "integer"
      ? "integer"
      : field.scalar === "float" || field.scalar === "decimal"
        ? "number"
        : field.scalar === "boolean"
          ? "boolean"
          : field.scalar === "schema" || field.scalar === "json"
            ? "object"
            : "string";
  if (field.scalar === "schema" || field.scalar === "json")
    throw new Error("Native composite inputs require canonical closed schemas");
  if (field.patterns.length)
    throw new Error(
      "Native pattern validation requires an explicit target mapping",
    );
  let schema: Row = { type: field.nullable ? [type, "null"] : type };
  if (field.minimum != null) schema.minimum = field.minimum;
  if (field.maximum != null) schema.maximum = field.maximum;
  if (field.min_length != null) schema.minLength = field.min_length;
  if (field.max_length != null) schema.maxLength = field.max_length;
  if (field.multiple_of != null)
    throw new Error("Native multiple-of validation requires explicit mapping");
  if (field.values.length) schema.enum = field.values;
  if (field.array)
    schema = {
      type: field.nullable ? ["array", "null"] : "array",
      items: schema,
    };
  return schema;
}
/** Bounded canonical JSON-schema interpreter; unsupported keywords fail deployment. */
export const nativeValidationFunction = `CREATE SCHEMA IF NOT EXISTS "_dryv";
CREATE TABLE IF NOT EXISTS "_dryv"."invalidations" (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,operation text NOT NULL);
CREATE OR REPLACE FUNCTION "_dryv"."validate_value"(s jsonb,v jsonb,defs jsonb DEFAULT NULL) RETURNS void LANGUAGE plpgsql IMMUTABLE SECURITY INVOKER SET search_path=pg_catalog,pg_temp AS $dryv$
DECLARE k text; t text; child jsonb; options jsonb; matched boolean; BEGIN
IF defs IS NULL THEN defs:=COALESCE(s->'$defs','{}'::jsonb); END IF;
IF s ? '$ref' THEN PERFORM "_dryv"."validate_value"(defs->substring(s->>'$ref' from 9),v,defs); RETURN; END IF;
IF s IS NULL THEN RAISE EXCEPTION 'Unresolved native schema'; END IF;
FOR k IN SELECT jsonb_object_keys(s) LOOP IF k NOT IN ('$defs','$ref','type','properties','required','additionalProperties','items','minItems','maxItems','minimum','maximum','minLength','maxLength','enum','anyOf','title','description') THEN RAISE EXCEPTION 'Unsupported native schema keyword %',k; END IF; END LOOP;
IF s ? 'anyOf' THEN matched:=FALSE; FOR options IN SELECT value FROM jsonb_array_elements(s->'anyOf') LOOP BEGIN PERFORM "_dryv"."validate_value"(options,v,defs); matched:=TRUE; EXCEPTION WHEN SQLSTATE 'P0001' THEN NULL; END; END LOOP; IF NOT matched THEN RAISE EXCEPTION 'validation_error'; END IF; RETURN; END IF;
t:=jsonb_typeof(v); IF t IS NULL THEN RAISE EXCEPTION 'validation_error'; END IF;
IF s ? 'type' AND NOT (s->'type'=to_jsonb(t) OR (s->'type'='"integer"'::jsonb AND t='number' AND (v#>>'{}')::numeric=trunc((v#>>'{}')::numeric)) OR (jsonb_typeof(s->'type')='array' AND ((s->'type') ? t OR ((s->'type') ? 'integer' AND t='number' AND (v#>>'{}')::numeric=trunc((v#>>'{}')::numeric))))) THEN RAISE EXCEPTION 'validation_error'; END IF;
IF s ? 'enum' AND NOT EXISTS(SELECT FROM jsonb_array_elements(s->'enum') e WHERE e.value=v) THEN RAISE EXCEPTION 'validation_error'; END IF;
IF t='object' THEN
 FOR k IN SELECT jsonb_array_elements_text(COALESCE(s->'required','[]'::jsonb)) LOOP IF NOT v ? k THEN RAISE EXCEPTION 'validation_error'; END IF; END LOOP;
 FOR k,child IN SELECT * FROM jsonb_each(v) LOOP IF s->'properties' ? k THEN PERFORM "_dryv"."validate_value"(s->'properties'->k,child,defs); ELSIF s->'additionalProperties'='false'::jsonb THEN RAISE EXCEPTION 'validation_error'; END IF; END LOOP;
ELSIF t='array' THEN IF (s ? 'minItems' AND jsonb_array_length(v)<(s->>'minItems')::integer) OR (s ? 'maxItems' AND jsonb_array_length(v)>(s->>'maxItems')::integer) THEN RAISE EXCEPTION 'validation_error'; END IF; FOR child IN SELECT value FROM jsonb_array_elements(v) LOOP PERFORM "_dryv"."validate_value"(s->'items',child,defs); END LOOP;
ELSIF t='number' THEN IF (s ? 'minimum' AND (v#>>'{}')::numeric<(s->>'minimum')::numeric) OR (s ? 'maximum' AND (v#>>'{}')::numeric>(s->>'maximum')::numeric) THEN RAISE EXCEPTION 'validation_error'; END IF;
ELSIF t='string' THEN IF (s ? 'minLength' AND length(v#>>'{}')<(s->>'minLength')::integer) OR (s ? 'maxLength' AND length(v#>>'{}')>(s->>'maxLength')::integer) THEN RAISE EXCEPTION 'validation_error'; END IF;
END IF; END $dryv$;`;

export async function reconcileRoutines(
  connection: import("./persistence.types").QueryConnection,
  store: string,
  routines: StoredRoutine[],
  allowDestructive = false,
): Promise<void> {
  const compiled = routines.map((routine) => ({
    routine,
    ddl: routine.provided
      ? "provided:" + JSON.stringify(routine)
      : compileRoutine(routine),
  }));
  await connection.query(nativeValidationFunction);
  await connection.query(
    'CREATE TABLE IF NOT EXISTS "_dryv"."routines" (store text NOT NULL,id text NOT NULL,evidence jsonb NOT NULL,PRIMARY KEY(store,id))',
  );
  const raw = json(
    await connection.query(
      'SELECT evidence FROM "_dryv"."routines" WHERE store=$1 ORDER BY id FOR UPDATE',
      [store],
    ),
  );
  if (!Array.isArray(raw)) throw new Error("Invalid routine evidence");
  const previous = raw.map((value) => row(row(value).evidence!));
  for (const prior of previous) {
    const name = String(prior.namespace) + "." + String(prior.name),
      kind = prior.kind === "procedure" ? "procedure" : "function";
    const signature = `${identifier(String(prior.namespace))}.${identifier(String(prior.name))}(jsonb,jsonb${kind === "procedure" ? ",jsonb" : ""})`;
    const observed = json(
      await connection.query(
        "SELECT pg_get_functiondef(to_regprocedure($1)) AS definition",
        [signature],
      ),
    );
    if (
      !Array.isArray(observed) ||
      row(observed[0]!).definition !== prior.definition
    )
      throw new Error(`Database drift at ${name}`);
    const desired = compiled.find((item) => item.routine.id === prior.id);
    if (!desired || desired.ddl !== prior.desired) {
      if (!allowDestructive)
        throw new Error(
          `Routine replacement/removal requires explicit intervention: ${name}`,
        );
      if (prior.provided !== true)
        await connection.query(`DROP ${kind.toUpperCase()} ${signature}`);
      await connection.query(
        'DELETE FROM "_dryv"."routines" WHERE store=$1 AND id=$2',
        [store, prior.id],
      );
    }
  }
  for (const { routine, ddl } of compiled) {
    if (
      previous.some((value) => value.id === routine.id && value.desired === ddl)
    )
      continue;
    const signature = `${identifier(routine.namespace)}.${identifier(routine.name)}(jsonb,jsonb${routine.kind === "procedure" ? ",jsonb" : ""})`;
    const found = json(
      await connection.query("SELECT to_regprocedure($1)::text AS identity", [
        signature,
      ]),
    );
    if (!Array.isArray(found)) throw new Error("Invalid routine observation");
    if (routine.provided) {
      if (row(found[0]!).identity === null)
        throw new Error(`Missing provided native implementation ${routine.id}`);
      const contract = json(
        await connection.query(
          "SELECT prokind,prosecdef,prorettype::regtype::text AS result FROM pg_proc WHERE oid=to_regprocedure($1)",
          [signature],
        ),
      );
      if (
        !Array.isArray(contract) ||
        contract.length !== 1 ||
        row(contract[0]!).prosecdef !== false ||
        row(contract[0]!).prokind !==
          (routine.kind === "function" ? "f" : "p") ||
        (routine.kind === "function" && row(contract[0]!).result !== "jsonb")
      )
        throw new Error(
          "Provided native implementation violates its invoker/JSON contract",
        );
    } else {
      if (row(found[0]!).identity !== null)
        throw new Error(`Unmanaged routine collision: ${routine.id}`);
      await connection.query(
        `CREATE SCHEMA IF NOT EXISTS ${identifier(routine.namespace)}`,
      );
      await connection.query(ddl);
    }
    const observed = json(
      await connection.query(
        "SELECT pg_get_functiondef(to_regprocedure($1)) AS definition",
        [signature],
      ),
    );
    if (!Array.isArray(observed)) throw new Error("Routine observation failed");
    const evidence = {
      id: routine.id,
      namespace: routine.namespace,
      name: routine.name,
      kind: routine.kind,
      provided: routine.provided ?? false,
      desired: ddl,
      definition: row(observed[0]!).definition,
    };
    await connection.query(
      'INSERT INTO "_dryv"."routines"(store,id,evidence) VALUES($1,$2,$3::jsonb)',
      [store, routine.id, JSON.stringify(evidence)],
    );
  }
}
