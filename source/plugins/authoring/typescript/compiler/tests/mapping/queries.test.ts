import { expect, test } from "bun:test";
import * as dryv from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";
import app from "#root/tests/fixtures/query-parity.js";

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
        operator: "starts-with",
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

function pagingGroup() {
  const group = dryv.dryv.group({ name: "catalogue" });
  const props = group.properties({
    Region: dryv.property.string(),
    Code: dryv.property.string(),
    State: dryv.property.string(),
    Count: dryv.property.number.integer(),
  });
  const entity = group
    .schema("Item", {
      region: dryv.field(props.Region),
      code: dryv.field(props.Code),
      state: dryv.field(props.State),
    })
    .facets({
      storage: dryv.storage("items").primaryKey("region", "code"),
    })
    .asRef();
  return { group, props, entity };
}

test("a constant predicate and a keyset lower to the query contract", () => {
  const { group, props, entity } = pagingGroup();
  group.queries({
    Published: dryv.readQuery
      .from(entity)
      .params({
        limit: props.Count,
        after: { value: props.Code, optional: true },
      })
      .where((row) => [row.fields.state.eqValue("published")])
      .select((row) => ({ code: row.fields.code }))
      .keyset((args) => ({
        limit: args.limit,
        after: args.after,
        maxLimit: 100,
      })),
  });
  const records = recordsFromState(
    dryv.dryv.app({ name: "paging" }).groups(group).snapshot(),
    "paging.ts",
  );
  expect(records.find((item) => item.kind === "query")?.value).toMatchObject({
    where: [{ kind: "comparison", operator: "equal", constant: "published" }],
    keyset: {
      limit: "limit",
      after: "after",
      max_limit: 100,
    },
  });
  const query = records.find((item) => item.kind === "query")?.value as {
    where: { parameter?: string }[];
  };
  expect(query.where[0]?.parameter).toBeUndefined();
});

test("input(schema, extra) adds parameters beside the schema fields", () => {
  const { group, props, entity } = pagingGroup();
  const filter = group
    .schema("Filter", { state: dryv.field(props.State) })
    .asRef();
  group.queries({
    Scan: dryv.readQuery
      .from(entity)
      .input(filter, { afterCode: { value: props.Code, optional: true } })
      .where((row, args) => [
        row.fields.state.eq(args.state),
        row.fields.code.compare("greater-than", args.afterCode),
      ])
      .select((row) => ({ code: row.fields.code })),
  });
  const query = recordsFromState(
    dryv.dryv.app({ name: "extra" }).groups(group).snapshot(),
    "extra.ts",
  ).find((item) => item.kind === "query")?.value as {
    parameters: Record<string, { optional: boolean }>;
  };
  expect(Object.keys(query.parameters).sort()).toEqual(["afterCode", "state"]);
  expect(query.parameters.afterCode?.optional).toBe(true);
  expect(query.parameters.state?.optional).toBe(false);
});

test("params(...) and input(schema) no longer drop each other silently", () => {
  const { group, props, entity } = pagingGroup();
  const filter = group
    .schema("Filter", { state: dryv.field(props.State) })
    .asRef();
  expect(() =>
    dryv.readQuery.from(entity).input(filter).params({ limit: props.Count }),
  ).toThrow("input(schema, extra)");
  expect(() =>
    dryv.readQuery.from(entity).params({ limit: props.Count }).input(filter),
  ).toThrow("input(schema, extra)");
});

test("increment lowers to an update assignment and rejects zero", () => {
  const group = dryv.dryv.group({ name: "counters" });
  const props = group.properties({
    Id: dryv.property.string.uuid(),
    Count: dryv.property.number.integer(),
  });
  const models = group.schemas({
    Counter: dryv
      .schema({ id: dryv.field(props.Id), count: dryv.field(props.Count) })
      .facets({ storage: dryv.storage("counters").primaryKey("id") }),
  });
  const state = dryv.mutation
    .update(models.Counter)
    .set(dryv.assign(models.Counter.fields.count, dryv.increment(2)))
    .toState();
  expect(state.set[0]?.value).toEqual({ kind: "increment", by: 2 });
  expect(() => dryv.increment(0)).toThrow("nonzero");
});

test("full-text matching, facet fields and sort choices retain schema references", () => {
  const { group, props, entity } = pagingGroup();
  const { Sort } = group.properties({
    Sort: dryv.property.enum({ BEST: "best", BY_CODE: "code" }),
  });
  group.queries({
    Find: dryv.readQuery
      .from(entity)
      .params({
        q: { value: props.Code, optional: true },
        sort: Sort,
        limit: props.Count,
        after: { value: props.Code, optional: true },
      })
      .select((row) => ({ code: row.fields.code }))
      .fullText((row, args) => ({
        parameter: args.q,
        fields: [row.fields.code, row.fields.region],
        facets: { states: row.fields.state },
        sort: args.sort,
        orders: {
          best: row.relevance(),
          code: row.fields.code.order("asc"),
        },
      }))
      .keyset((args) => ({
        limit: args.limit,
        after: args.after,
        maxLimit: 20,
      })),
  });
  const records = recordsFromState(
    dryv.dryv.app({ name: "search" }).groups(group).snapshot(),
    "search.ts",
  );
  const field = (name: string) => ({
    $ref: "#/schemas/catalogue.Item",
    field: name,
  });
  expect(
    records.find((item) => item.kind === "query")?.value.full_text,
  ).toEqual({
    parameter: "q",
    fields: [field("code"), field("region")],
    facets: { states: field("state") },
    sort: "sort",
    orders: {
      best: "relevance",
      code: { column: { path: [], field: field("code") }, direction: "asc" },
    },
  });
});

test("full-text fields cannot silently lose a relation path", () => {
  const { entity, props } = pagingGroup();
  const read = dryv.readQuery.from(entity).params({ q: props.Code });
  expect(() =>
    read.fullText((row, args) => ({
      parameter: args.q,
      fields: [row.follow(entity.fields.code, entity).fields.code],
    })),
  ).toThrow("root row");
  read.fullText((row, args) => ({
    parameter: args.q,
    fields: [row.fields.code],
  }));
  expect(() =>
    read.fullText((row, args) => ({
      parameter: args.q,
      fields: [row.fields.state],
    })),
  ).toThrow("only declare fullText once");
});

test("aggregate and exists selections lower to the canonical read selections", () => {
  const group = dryv.dryv.group({ name: "totals" });
  const props = group.properties({
    Id: dryv.property.string(),
    Amount: dryv.property.number.double(),
    Flag: dryv.property.boolean(),
  });
  const account = group.schema("Account", { id: dryv.field(props.Id) }).asRef();
  const entry = group
    .schema("Entry", {
      account: dryv.field(props.Id),
      amount: dryv.field(props.Amount),
    })
    .asRef();
  group.queries({
    Balances: dryv.readQuery.from(account).select((row) => {
      const entries = row.reverse(entry.field("account"), entry);
      return {
        id: row.fields.id,
        balance: entries.sum(entries.fields.amount, props.Amount),
        largest: entries.max(entries.fields.amount, props.Amount),
        used: entries.exists(props.Flag),
      };
    }),
  });
  const records = recordsFromState(
    dryv.dryv.app({ name: "totals" }).groups(group).snapshot(),
    "totals.ts",
  );
  const select = records.find((record) => record.kind === "query")?.value
    .select as Record<string, unknown>;
  expect(select.balance).toMatchObject({
    kind: "aggregate",
    function: "sum",
    field: { $ref: "#/schemas/totals.Entry", field: "amount" },
    value: { $ref: "#/properties/primitives/totals.Amount" },
    path: [{ direction: "reverse" }],
  });
  expect(select.largest).toMatchObject({ kind: "aggregate", function: "max" });
  expect(select.used).toMatchObject({
    kind: "exists",
    value: { $ref: "#/properties/primitives/totals.Flag" },
  });
});
