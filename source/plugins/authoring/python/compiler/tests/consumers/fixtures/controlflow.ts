import {
  dryv,
  expression,
  failure,
  field,
  operation,
  property,
  schema,
  transactionQuery,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "controlflow" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({ Count: property.number.integer() });
const models = domain.schemas({
  Request: schema({ amount: field(values.Count) }),
  Response: schema({ total: field(values.Count) }),
});
const rules = domain.expressions({
  Positive: expression.greaterThan(
    expression.context("amount"),
    expression.value(0),
  ),
  Increment: expression.add(expression.context("amount"), expression.value(1)),
});
const failures = domain.failures({ Denied: failure("DENIED") });
const operations = domain.operations({
  Signal: operation()
    .effects({ reads: ["main"], transaction: "participant" })
    .failures(failures.Denied),
});
domain.queries({
  Plan: transactionQuery({ store: "main" })
    .input(models.Request)
    .output(models.Response)
    .steps((tx) => {
      const amount = { amount: tx.input.amount };
      tx.require(rules.Positive, amount, failures.Denied);
      tx.branch(
        "choose",
        rules.Positive,
        amount,
        (branch) =>
          branch.savepoint(
            "recoverable",
            (nested) => {
              nested.call("accepted", operations.Signal, {});
            },
            { recover: [failures.Denied] },
          ),
        (branch) => {
          branch.call("declined", operations.Signal, {});
        },
      );
      const total = tx.evaluate(
        "increment",
        rules.Increment,
        amount,
        values.Count,
      );
      return { total };
    }),
});
export default dryv
  .app({ name: "controlflow" })
  .groups(domain)
  .stores({ main: {} })
  .provides(operations.Signal)
  .accessStore("main");
