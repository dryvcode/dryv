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
    text: field(values.Text).query({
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
    count: field(values.Count).query({
      filter: [
        "greaterThan",
        "greaterThanOrEqual",
        "lessThan",
        "lessThanOrEqual",
        "between",
      ],
    }),
    date: field(values.Date).query({ filter: ["before", "after", "between"] }),
    maybe: field(values.Text)
      .optional()
      .nullable()
      .query({ filter: ["isNull", "isNotNull", "exists", "notExists"] }),
    values: field(values.Count)
      .array({ min: 1 })
      .query({
        filter: [
          "contains",
          "containsAny",
          "containsAll",
          "isEmpty",
          "isNotEmpty",
        ],
      }),
    state: field(values.State).query({ filter: ["equal", "in"] }),
    rank: field(values.Rank).query({ filter: ["before", "after"], sort: true }),
    active: field(values.Flag).query({ filter: ["equal", "notIn"] }),
  }),
});
export default dryv.app({ name: "fieldfilters" }).groups(domain);
