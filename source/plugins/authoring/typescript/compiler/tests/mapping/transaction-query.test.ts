import { expect, test } from "bun:test";
import {
  dryv,
  field,
  property,
  schema,
  operation,
  transactionQuery,
  operationStep,
  workflow,
} from "@dryvcode/author";
import { recordsFromState } from "#/mapping/document";
test("transaction authoring lowers ordered typed calls and optional compensation", () => {
  const group = dryv.group({ name: "content" });
  const p = group.properties({ Text: property.string() });
  const shapes = group.schemas({
    Input: schema({ id: field(p.Text) }),
    Result: schema({ id: field(p.Text) }),
  });
  const calls = group.operations({
    Read: operation().input(shapes.Input).output(shapes.Result),
    Write: operation().input(shapes.Input).output(shapes.Result),
    Undo: operation().input({ id: p.Text }),
  });
  const query = transactionQuery({ store: "main", isolation: "serializable" })
    .input(shapes.Input)
    .output(shapes.Result)
    .steps((tx) => {
      const first = tx.call("first", calls.Read, { id: tx.input.id });
      tx.savepoint("optional", (sp) => {
        sp.call("optionalWrite", calls.Write, { id: first.id });
      });
      return tx.call("last", calls.Write, { id: first.id });
    });
  const queries = group.queries({ Publish: query });
  const ops = group.operations({
    Publish: operation()
      .input(shapes.Input)
      .output(shapes.Result)
      .query(queries.Publish),
  });
  const flow = workflow().inputs(shapes.Input).outputs(shapes.Result);
  const publish = operationStep(ops.Publish).input(0, flow.input(0));
  publish.compensate(calls.Undo).input(0, publish.output(0).at("id"));
  flow
    .steps({ publish })
    .start("publish")
    .bindOutput(0, publish.output(0))
    .onFailure("compensate")
    .onCancel("compensate")
    .onRaceLoss("compensate");
  group.workflows({ PublishFlow: flow });
  const records = recordsFromState(
    dryv.app({ name: "proof" }).groups(group).stores({ main: {} }).snapshot(),
    "contracts/tx.ts",
  );
  expect(records.find((item) => item.kind === "query")?.value).toMatchObject({
    kind: "transaction",
    store: { $ref: "#/stores/main" },
    steps: [
      { name: "first", kind: "call" },
      { name: "optional", kind: "savepoint" },
      { name: "last", kind: "call" },
    ],
    result: { kind: "step", step: "last" },
  });
  expect(records.find((item) => item.kind === "workflow")?.value).toMatchObject(
    {
      on_failure: "compensate",
      on_cancel: "compensate",
      on_race_loss: "compensate",
      steps: {
        publish: {
          compensation: { operation: { $ref: "#/operations/content.Undo" } },
        },
      },
    },
  );
});

test("schema fields named state remain symbolic transaction data", () => {
  const group = dryv.group({ name: "names" });
  const p = group.properties({ Text: property.string() });
  const shapes = group.schemas({
    Input: schema({ state: field(p.Text) }),
    Output: schema({ id: field(p.Text) }),
  });
  const calls = group.operations({
    Read: operation().input({ id: p.Text }).output(shapes.Output),
  });
  group.queries({
    ReadState: transactionQuery({ store: "main" })
      .input(shapes.Input)
      .output(shapes.Output)
      .steps((tx) => tx.call("read", calls.Read, { id: tx.input.state })),
  });
  const records = recordsFromState(
    dryv.app({ name: "proof" }).groups(group).stores({ main: {} }).snapshot(),
    "contracts/state.ts",
  );
  expect(records.find((item) => item.kind === "query")?.value).toMatchObject({
    steps: [{ input: { fields: { id: { kind: "input", path: ["state"] } } } }],
  });
});

test("custom operations declare portable effects and reject external transaction participation", () => {
  const custom = operation().effects({
    reads: ["main"],
    writes: ["main"],
    transaction: "participant",
  });
  expect(custom.toState().effects).toEqual({
    reads: ["main"],
    writes: ["main"],
    external: false,
    transaction: "participant",
  });
  expect(() =>
    operation().effects({ external: true, transaction: "participant" }),
  ).toThrow("external");
});

test("read-backed guard calls and a typed require lower with schema input/output", async () => {
  const { readQuery, storage, expression, context, value, failure } =
    await import("@dryvcode/author");
  const group = dryv.group({ name: "geo" });
  const p = group.properties({
    Id: property.string.uuid(),
    Depth: property.number.integer(),
  });
  const models = group.schemas({
    Level: schema({ id: field(p.Id), depth: field(p.Depth) })
      .role("entity")
      .facets({ storage: storage("levels").store("main").primaryKey("id") }),
    Key: schema({ id: field(p.Id) }),
    GuardInput: schema({ levelId: field(p.Id) }).tags("guard:area"),
  });
  const failures = group.failures({ Invalid: failure("invalid_depth") });
  const rules = group.expressions({
    Positive: expression.greaterThan(context("level", "depth"), value(0)),
  });
  const reads = group.queries({
    Depth: readQuery
      .from(models.Level)
      .input(models.Key)
      .where((row, args) => [row.fields.id.eq(args.id)])
      .select((row) => ({ depth: row.fields.depth }))
      .zeroOrOne(),
  });
  const outputs = group.schemas({ Depth: schema.fromQuery(reads.Depth) });
  const operations = group.operations({
    Depth: operation()
      .input(models.Key)
      .output(outputs.Depth)
      .queryFromInput(reads.Depth, { missing: failures.Invalid })
      .failures(failures.Invalid),
  });
  group.queries({
    Guard: transactionQuery({ store: "main" })
      .input(models.GuardInput)
      .output(models.GuardInput)
      .steps((tx) => {
        const level = tx.call("level", operations.Depth, {
          id: tx.input.levelId,
        });
        tx.require(rules.Positive, { level }, failures.Invalid);
        return { levelId: tx.input.levelId };
      }),
  });
  const records = recordsFromState(
    dryv.app({ name: "guard" }).groups(group).stores({ main: {} }).snapshot(),
    "guard.ts",
  );
  expect(
    records.find((item) => item.kind === "query" && item.name === "geo.Guard")
      ?.value,
  ).toMatchObject({
    kind: "transaction",
    input: { $ref: "#/schemas/geo.GuardInput" },
    steps: [
      { kind: "call", operation: { $ref: "#/operations/geo.Depth" } },
      { kind: "require", rule: { $ref: "#/expressions/geo.Positive" } },
    ],
  });
  expect(
    records.find(
      (item) => item.kind === "schema" && item.name === "geo.GuardInput",
    )?.value,
  ).toMatchObject({ tags: ["guard:area"] });
});
