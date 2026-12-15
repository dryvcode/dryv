import {
  dryv,
  field,
  operation,
  policy,
  property,
  schema,
} from "@dryvcode/author";

const g = dryv.group({ name: "orders" });
const v = g.properties({ Id: property.string.uuid() });
const policies = g.policies({ Member: policy().provides({ tenant: v.Id }) });
const models = g.schemas({ Draft: schema({ reference: field(v.Id) }) });
const submit = operation()
  .input({ draft: models.Draft })
  .requires(policies.Member);
submit.confirm(submit.inputField("draft").at("reference"));
submit.idempotentBy(submit.inputField("draft").at("reference"), {
  boundary: { policy: policies.Member, name: "tenant" },
  retention: 3600,
});
g.operations({
  Submit: submit,
  Refresh: operation().idempotentBy(
    { client: true },
    { boundary: "caller", retention: 60 },
  ),
});
export default dryv.app({ name: "orders" }).groups(g);
