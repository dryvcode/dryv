import {
  daily,
  dryv,
  field,
  operation,
  policy,
  property,
  schedule,
  schema,
} from "@dryvcode/author";

const g = dryv.group({ name: "records" });
const v = g.properties({ Id: property.string.uuid() });
const policies = g.policies({
  Member: policy().provides({ tenant: v.Id }),
  Admin: policy().custom().role("authorization"),
});
const models = g.schemas({
  Record: schema({ tenant: field(v.Id) }).ownedBy("tenant", {
    policy: policies.Member,
    name: "tenant",
  }),
});
g.operations({
  Inspect: operation()
    .output(models.Record)
    .requires(policies.Admin)
    .across(models.Record)
    .facets({ schedule: schedule(daily(3, 0, "Africa/Nairobi")) }),
});
export default dryv.app({ name: "records" }).groups(g);
