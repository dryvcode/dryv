import {
  dryv,
  field,
  operation,
  projection,
  property,
  schema,
  source,
  type InferRefField,
} from "#root/src/index";

const users = dryv.group({ name: "users" });
const values = users.properties({
  Id: property.string.uuid(),
  Text: property.string(),
  Count: property.number.integer(),
});

const schemas = users.schemas({
  User: schema({
    id: field(values.Id).system(),
    slug: field(values.Text).createOnly(),
    name: field(values.Text).query({ filter: ["contains"] }),
    optionalCount: field(values.Count)
      .optional()
      .query({ filter: ["exists", "greaterThan"] }),
    nullableCount: field(values.Count)
      .nullable()
      .query({ filter: ["isNull", "lessThan"] }),
    tags: field(values.Text)
      .array()
      .query({ filter: ["containsAny"] }),
    secret: field(values.Text).sensitive(),
    plain: field(values.Text),
  }),
});

field(values.Count)
  .optional()
  .query({ filter: ["exists"] });
field(values.Count)
  .nullable()
  .query({ filter: ["isNull"] });
field(values.Count)
  .array()
  .query({ filter: ["containsAny"] });

// @ts-expect-error required fields do not expose optional-presence query operators
field(values.Count).query({ filter: ["exists"] });
// @ts-expect-error non-nullable fields do not expose null query operators
field(values.Count).query({ filter: ["isNull"] });
// @ts-expect-error scalar fields do not expose array query operators
field(values.Count).query({ filter: ["containsAny"] });

const queried = field(values.Text).query({ filter: ["equal"] });
// @ts-expect-error shape-changing methods are unavailable after query is configured
queried.optional();

const createProjection = projection(schemas.User).create();
createProjection.pick("name", "slug", "plain");
// @ts-expect-error create projections exclude system-managed fields
createProjection.pick("id");
// @ts-expect-error purpose projections exclude sensitive fields by default
createProjection.pick("secret");

const editProjection = projection(schemas.User).edit();
editProjection.pick("name", "plain");
// @ts-expect-error edit projections exclude create-only fields
editProjection.pick("slug");

const queryProjection = projection(schemas.User).query();
queryProjection.pick("name", "optionalCount", "nullableCount", "tags");
// @ts-expect-error query projections only expose query-capable fields
queryProjection.pick("plain");

const renamed = projection(schemas.User)
  .read()
  .pick("name")
  .rename({ name: "displayName" });
const optionalRenamed = renamed.usage({
  displayName: { optional: true },
});
// @ts-expect-error renamed projections use the new output key
renamed.usage({ name: { optional: true } });

const projected = users.schemas({
  UserRead: schema({}).projection(optionalRenamed),
});
projected.UserRead.field("displayName");
// @ts-expect-error projected refs expose output names rather than replaced source names
projected.UserRead.field("name");

type UserReadFields = NonNullable<typeof projected.UserRead.__fields>;
type DisplayName = InferRefField<UserReadFields["displayName"]>;
const optionalDisplayName: DisplayName = undefined;
void optionalDisplayName;

const operations = users.operations({
  Lookup: operation().input({ id: values.Id }).output(schemas.User),
});
source.resolve(operations.Lookup).output().input("id", source.value());
source.resolve(operations.Lookup).output().input(
  // @ts-expect-error source bindings must name real operation input fields
  "missing",
  source.value(),
);
source.resolve(operations.Lookup).output();

property.string().examples("alice", "bob");
// @ts-expect-error property examples are checked against the inferred value type
property.string().examples(123);

void projected;
