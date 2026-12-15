import {
  dryv,
  expression,
  field,
  policy,
  property,
  schema,
} from "@dryvcode/author";

const domain = dryv.group({ name: "policycontexts" });
const values = domain.properties({
  Id: property.string.uuid(),
  Flag: property.boolean(),
});
const models = domain.schemas({
  Request: schema({ user: field(values.Id) }),
  Actor: schema({ id: field(values.Id) }),
});
const rules = domain.expressions({
  Enabled: expression.context<boolean>("enabled"),
});
domain.policies({
  Manage: policy()
    .requires({ request: models.Request, enabled: values.Flag })
    .provides({ actor: models.Actor, id: values.Id })
    .rule(rules.Enabled)
    .role("authorization")
    .description(
      "Requires caller context and exposes implementation-provided actor values",
    ),
});
export default dryv.app({ name: "policycontexts" }).groups(domain);
