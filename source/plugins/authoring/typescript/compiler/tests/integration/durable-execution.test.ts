import { expect, test } from "bun:test";
import {
  dryv,
  event,
  eventInput,
  eventLiteral,
  eventObject,
  field,
  forkStep,
  joinStep,
  operation,
  operationStep,
  property,
  schema,
  waitFor,
  workflow,
} from "@dryvcode/author";
import { recordsFromState } from "#/mapping/document";

test("durable authoring lowers payloads, store ownership, paths and paired joins", () => {
  const group = dryv.group({ name: "durable" });
  const props = group.properties({ Text: property.string() });
  const schemas = group.schemas({
    Payload: schema({ value: field(props.Text) }),
  });
  const events = group.events({
    Done: event().payload(schemas.Payload).delivery("at-least-once"),
  });
  const ops = group.operations({
    Echo: operation()
      .input(schemas.Payload)
      .output(schemas.Payload)
      .emission(events.Done, eventObject({ value: eventInput("value") })),
  });
  const flow = workflow().inputs(schemas.Payload).outputs(schemas.Payload);
  const left = operationStep(ops.Echo).input(0, flow.input(0));
  const right = operationStep(ops.Echo).input(0, flow.input(0));
  const join = joinStep("fork", "first-success")
    .outputs(schemas.Payload)
    .bindOutput("left", 0, left.output(0))
    .bindOutput("right", 0, right.output(0));
  const wait = waitFor(events.Done).correlate(
    ["value"],
    flow.input(0).at("value"),
  );
  flow
    .steps({ fork: forkStep("join"), left, right, join, wait })
    .start("fork")
    .transition("fork", "left")
    .transition("fork", "right")
    .transition("left", "join")
    .transition("right", "join")
    .transition("join", "wait")
    .bindOutput(0, join.output(0));
  const flows = group.workflows({ Race: flow });
  const app = dryv
    .app({ name: "worker" })
    .groups(group)
    .execution("control", flows.Race)
    .stores({ control: { execution: { namespace: "execution_control" } } });
  const records = recordsFromState(app.snapshot(), "contracts/durable.ts");
  expect(records.find((row) => row.kind === "operation")?.value).toMatchObject({
    emissions: [
      {
        event: { $ref: "#/events/durable.Done" },
        payload: {
          kind: "object",
          fields: { value: { kind: "input", path: ["value"] } },
        },
      },
    ],
  });
  expect(records.find((row) => row.kind === "workflow")?.value).toMatchObject({
    steps: {
      fork: {
        kind: "fork",
        join: { $ref: "#/workflows/durable.Race", step: "join" },
      },
      join: { kind: "join", mode: "first-success" },
      wait: {
        correlation: [{ event_path: ["value"], source: { path: ["value"] } }],
      },
    },
  });
  expect(
    records.find((row) => row.kind === "application")?.value,
  ).toMatchObject({
    execution: {
      store: { $ref: "#/stores/control" },
      workflows: [{ $ref: "#/workflows/durable.Race" }],
    },
  });
  expect(eventLiteral(null)).toEqual({ kind: "literal", value: null });
});
