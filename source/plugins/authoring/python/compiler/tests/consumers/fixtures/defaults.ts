import { dryv, field, property, schema } from "@dryvcode/author";

const domain = dryv.group({ name: "defaults" });
const values = domain.properties({ Text: property.string() });
domain.schemas({
  Entry: schema({
    omitted: field(values.Text).nullable(),
    explicit: field(values.Text).nullable().default(null),
    literal: field(values.Text).default("fallback"),
  }),
});

export default dryv.app({ name: "defaults" }).groups(domain);
