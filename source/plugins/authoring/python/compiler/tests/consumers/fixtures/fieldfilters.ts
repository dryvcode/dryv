import { dryv, field, property, schema } from "@dryvcode/author";

const domain = dryv.group({ name: "fieldfilters" });
const values = domain.properties({
  Text: property.string(),
  Count: property.number.integer(),
  Date: property.temporal.date(),
  Flag: property.boolean(),
  State: property.enum({ ACTIVE: "active", CLOSED: "closed" }),
  Rank: property.enum({ ACTIVE: "active", CLOSED: "closed" }).ordered(),
});
domain.schemas({
  Selection: schema({
    text: field(values.Text).find({
      filter: [
        "equal",
        "notEqual",
        "in",
        "notIn",
        "contains",
        "startsWith",
        "endsWith",
      ],
      sort: true,
      search: true,
    }),
    count: field(values.Count).find({
      filter: [
        "greaterThan",
        "greaterThanOrEqual",
        "lessThan",
        "lessThanOrEqual",
        "between",
      ],
    }),
    date: field(values.Date).find({ filter: ["before", "after", "between"] }),
    maybe: field(values.Text)
      .optional()
      .nullable()
      .find({ filter: ["isNull", "isNotNull", "exists", "notExists"] }),
    values: field(values.Count)
      .array({ min: 1 })
      .find({
        filter: [
          "contains",
          "containsAny",
          "containsAll",
          "isEmpty",
          "isNotEmpty",
        ],
      }),
    state: field(values.State).find({ filter: ["equal", "in"] }),
    rank: field(values.Rank).find({ filter: ["before", "after"], sort: true }),
    active: field(values.Flag).find({ filter: ["equal", "notIn"] }),
  }),
});
export default dryv.app({ name: "fieldfilters" }).groups(domain);
