import {
  dryv,
  expression,
  event,
  failure,
  field,
  operation,
  operationStep,
  port,
  property,
  schema,
  transactionQuery,
  waitFor,
  workflow,
  WorkflowValueSource,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "structured" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({ Text: property.string() });
const countries = domain.properties({
  Country: property
    .composite({ code: field(values.Text) })
    .description("Country code"),
});
const addresses = domain.properties({
  Address: property
    .composite({ city: field(values.Text), country: field(countries.Country) })
    .tags("address"),
});
const accounts = domain.schemas({
  Account: schema({ address: field(addresses.Address) }),
});
const models = domain.schemas({
  Request: schema({ account: field(accounts.Account) }),
  Result: schema({ code: field(values.Text) }),
});
const rules = domain.expressions({
  InRegion: expression.equal(
    expression.context("request", "account", "address", "country", "code"),
    expression.value("KE"),
  ),
  AddressOf: expression.context("request", "account", "address"),
});
const failures = domain.failures({ Invalid: failure("OUTSIDE_REGION") });
const operations = domain.operations({
  Lookup: operation()
    .input(models.Request)
    .output(addresses.Address)
    .effects({ reads: ["main"], transaction: "participant" }),
  Echo: operation()
    .input({ code: values.Text })
    .output(values.Text)
    .effects({ reads: ["main"], transaction: "participant" }),
});
domain.queries({
  CodePlan: transactionQuery({ store: "main" })
    .input(models.Request)
    .output(models.Result)
    .steps((tx) => {
      tx.require(rules.InRegion, { request: tx.input }, failures.Invalid);
      const address = tx.call("lookup", operations.Lookup, {
        account: tx.input.account,
      });
      const echoed = tx.call("echo", operations.Echo, {
        code: address.country.code,
      });
      return { code: echoed };
    }),
});
domain.queries({
  DirectCodePlan: transactionQuery({ store: "main" })
    .input(models.Request)
    .output(models.Result)
    .steps((tx) => {
      const address = tx.evaluate(
        "address",
        rules.AddressOf,
        { request: tx.input },
        addresses.Address,
      );
      return { code: address.country.code };
    }),
});
const flow = workflow()
  .inputs(port("request", models.Request))
  .outputs(port("code", values.Text));
const lookup = operationStep(operations.Lookup).input(0, flow.input(0));
// The official .at() result is opaque; its public typed source constructor supplies the contract.
const code = new WorkflowValueSource<string>(() =>
  lookup.output(0).at("country", "code").toState(),
);
const echo = operationStep(operations.Echo).input(0, code);
flow
  .steps({ lookup, echo })
  .start("lookup")
  .transition("lookup", "echo")
  .bindOutput(0, echo.output(0));
domain.workflows({ CodeFlow: flow });
const events = domain.events({
  AddressChanged: event().payload(addresses.Address).delivery("at-least-once"),
});
const changedFlow = workflow()
  .inputs(port("city", values.Text))
  .outputs(port("code", values.Text));
const changed = waitFor(events.AddressChanged).correlate(
  ["city"],
  changedFlow.input(0),
);
const changedCode = new WorkflowValueSource<string>(() =>
  changed.payload().at("country", "code").toState(),
);
changedFlow.steps({ changed }).start("changed").bindOutput(0, changedCode);
domain.workflows({ AddressFlow: changedFlow });
export default dryv
  .app({ name: "structured" })
  .groups(domain)
  .stores({ main: {} })
  .provides(operations.Lookup, operations.Echo)
  .accessStore("main");
