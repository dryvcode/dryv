import { expect, test } from "bun:test";
import * as dryv from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";
import app from "./fixtures/query-parity.js";

test("binds a named query to an operation with an inferred array result", () => {
  const records = recordsFromState(app.snapshot(), "queries.ts");

  expect(
    records.find((record) => record.kind === "query")?.value,
  ).toMatchObject({
    root: { $ref: "#/schemas/reference.Scheme" },
    where: [
      {
        column: {
          field: { $ref: "#/schemas/reference.Scheme", field: "code" },
        },
        operator: "prefix",
        parameter: "prefix",
      },
    ],
  });
  expect(
    records.find((record) => record.name === "reference.SchemeRow")?.value
      .from_query,
  ).toEqual({
    query: { $ref: "#/queries/reference.ByCode" },
    selection_path: [],
  });
  expect(
    records.find((record) => record.name === "reference.ListSchemes")?.value,
  ).toMatchObject({
    output: { value: { $ref: "#/schemas/reference.SchemeRow" }, array: {} },
    query: {
      query: { $ref: "#/queries/reference.ByCode" },
      parameters: {
        prefix: {
          kind: "input",
          port: {
            $ref: "#/operations/reference.ListSchemes",
            direction: "input",
            field: "prefix",
          },
        },
      },
    },
  });
});

test("lowers inherited and projected query inputs into explicit bindings", () => {
  const group = dryv.dryv.group({ name: "catalogue" });
  const { Code, Integer } = group.properties({
    Code: dryv.property.string(),
    Integer: dryv.property.number.integer(),
  });
  const entity = group.schema("Scheme", { code: dryv.field(Code) }).asRef();
  const base = group
    .schema("Page", { limit: dryv.field(Integer).optional() })
    .abstract()
    .asRef();
  const input = group
    .schema("Filter", { code: dryv.field(Code) })
    .extends(base)
    .asRef();
  const projected = group.schemas({
    Request: dryv
      .schema({})
      .projection(dryv.projection(input).custom().pick("code", "limit")),
  }).Request;
  const query = group.queries({
    Scan: dryv.readQuery
      .from(entity)
      .input(projected)
      .where((row, args) => {
        // @ts-expect-error A numeric page limit cannot match a text column.
        row.fields.code.eq(args.limit);
        // @ts-expect-error The argument must exist on the effective input.
        row.fields.code.eq(args.unknown);
        return [row.fields.code.eq(args.code)];
      })
      .select((row) => ({ code: row.fields.code })),
  }).Scan;
  const row = group.schemas({ Row: dryv.schema.fromQuery(query) }).Row;
  const operation = dryv
    .operation()
    .input(projected)
    .output(row, { array: true });
  group.operation("Browse", operation.queryFromInput(query));
  const project = dryv.dryv.app({ name: "schema-input" }).groups(group);
  const records = recordsFromState(project.snapshot(), "schema-input.ts");
  expect(
    records.find((record) => record.kind === "query")?.value.parameters,
  ).toEqual({
    code: {
      value: { $ref: "#/properties/primitives/catalogue.Code" },
      optional: false,
    },
    limit: {
      value: { $ref: "#/properties/primitives/catalogue.Integer" },
      optional: true,
    },
  });
  expect(
    records.find((record) => record.kind === "operation")?.value.query,
  ).toMatchObject({
    parameters: {
      code: { kind: "input", port: { direction: "input", field: "code" } },
      limit: { kind: "input", port: { direction: "input", field: "limit" } },
    },
  });

  const other = group.schema("Other", { code: dryv.field(Integer) }).asRef();
  group.operation(
    "Wrong",
    dryv
      .operation()
      .input(other)
      // @ts-expect-error The input code is numeric but the query expects text.
      .queryFromInput(query),
  );
  expect(() => recordsFromState(project.snapshot(), "schema-input.ts")).toThrow(
    "same registered schema",
  );
});

test("query rules and computed selections reuse named typed expressions", () => {
  const group = dryv.dryv.group({ name: "computed" });
  const props = group.properties({
    Text: dryv.property.string(),
    Flag: dryv.property.boolean(),
  });
  const item = group.schema("Item", { id: dryv.field(props.Text) }).asRef();
  const rules = group.expressions({ Matches: dryv.expression.value(true) });
  group.queries({
    Rows: dryv.readQuery
      .from(item)
      .rules(rules.Matches)
      .select((row) => ({
        id: row.fields.id,
        matches: row.compute(rules.Matches, props.Flag),
      })),
  });
  const query = recordsFromState(
    dryv.dryv.app({ name: "computed" }).groups(group).snapshot(),
    "computed.ts",
  ).find((item) => item.kind === "query");
  expect(query?.value).toMatchObject({
    rules: [{ $ref: "#/expressions/computed.Matches" }],
    select: {
      matches: {
        kind: "expression",
        rule: { $ref: "#/expressions/computed.Matches" },
        value: { $ref: "#/properties/primitives/computed.Flag" },
      },
    },
  });
});
