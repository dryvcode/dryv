import {
  context,
  dryv,
  dynamic,
  event,
  expression,
  field,
  operation,
  policy,
  property,
  ref,
  schema,
  source,
  unknown,
  value,
} from "#root/src/index";

const shared = dryv.group({ name: "shared" });
const sharedProperties = shared.properties({
  Id: property.string.uuid(),
  Name: property.string(),
  Count: property.number.integer(),
  CreatedAt: property.temporal.instant().precision("millisecond"),
});

const usersGroup = dryv.group({ name: "users" });
const expressions = usersGroup.expressions({
  DefaultName: value("unknown"),
  CurrentDate: expression.date(
    expression.inTimeZone(expression.now(), "Africa/Nairobi"),
  ),
  IsOwner: expression.equal(context("actor", "id"), context("resource", "id")),
});
const users = usersGroup.schemas({
  User: schema({
    id: field(sharedProperties.Id).system(),
    name: field(sharedProperties.Name)
      .default(expressions.DefaultName)
      .query({ filter: ["equal", "contains"] }),
    count: field(sharedProperties.Count).query({
      filter: ["greaterThan", "between"],
    }),
    createdAt: field(sharedProperties.CreatedAt).query({
      filter: ["before", "between"],
    }),
    opaque: field(unknown()),
    runtime: field(dynamic()).optional(),
  }),
});

const policies = usersGroup.policies({
  authenticated: policy()
    .requires({ actor: users.User })
    .rule(expressions.IsOwner),
});
const events = usersGroup.events({
  userCreated: event().payload(users.User),
});
const operations = usersGroup.operations({
  ListUsers: operation().output(users.User),
  GetUser: operation().input({ id: sharedProperties.Id }).output(users.User),
});

usersGroup.schemas({
  UserChoice: schema({
    user: field(users.User).sources({
      choices: source.options(operations.ListUsers).output(),
    }),
    selectedId: field(sharedProperties.Id).sources({
      resolver: source
        .resolve(operations.GetUser)
        .output()
        .input("id", source.value()),
    }),
  }),
});

operation()
  .emits(events.userCreated)
  .authenticated()
  .requires(policies.authenticated);

// Raw reusable definitions must be registered before another declaration can use them.
// @ts-expect-error raw properties are definitions, not registered field targets
field(property.string.uuid());
// @ts-expect-error raw schemas are definitions, not registered type refs
ref(schema({}));
// @ts-expect-error raw events must be registered before operations can emit them
operation().emits(event());
// @ts-expect-error operations emit registered events, not schemas
operation().emits(users.User);
// @ts-expect-error ref() accepts registered reusable values, not policies
ref(policies.authenticated);
// @ts-expect-error intrinsic unknown is not a reusable value declaration
ref(unknown());
// @ts-expect-error event payloads require registered reusable value refs
event().payload(schema({}));
// @ts-expect-error policy rules require registered expression refs
policy().rule(expression.equal(value(1), value(1)));
// @ts-expect-error schema defaults require canonical values or registered expression refs
field(sharedProperties.Name).default(value("raw"));
// @ts-expect-error temporal dynamic bounds require registered expression refs
property.temporal.date({ range: { max: expression.now() } });
property.composite({ name: field(sharedProperties.Name) }).invariants(
  // @ts-expect-error composite invariants require registered expression refs
  expression.equal(value(1), value(1)),
);
property.union({
  discriminant: "kind",
  members: {
    id: sharedProperties.Id,
    // @ts-expect-error intrinsic dynamic cannot be a reusable union member
    bad: dynamic(),
  },
});
// @ts-expect-error reusable unions use named members, not positional arguments
property.union(sharedProperties.Id, sharedProperties.Name);
// @ts-expect-error integer is a number mode, not a root property helper
property.integer();
// @ts-expect-error temporal values are first-class, not primitive date helpers
property.date();

const getUserDefinition = operation()
  .input({ id: sharedProperties.Id })
  .output(users.User);
getUserDefinition.idempotentBy("id", { boundary: "caller", retention: 3600 });
// @ts-expect-error idempotency key must name a real input field
getUserDefinition.idempotentBy("missing", {
  boundary: "caller",
  retention: 3600,
});
// @ts-expect-error an unbounded replay window is not allowed
getUserDefinition.idempotentBy({ client: true }, { boundary: "caller" });
getUserDefinition.in.id;
getUserDefinition.out;
// @ts-expect-error operation input has no such field
getUserDefinition.in.missing;
// @ts-expect-error an operation without an output has no output ref
operation().out.toState();
const listUsersDefinition = operation().input(users.User);
// A schema input is referenced whole.
listUsersDefinition.in.toState();
listUsersDefinition.idempotentBy("id", { boundary: "caller", retention: 3600 });
// @ts-expect-error a single input must be a schema; properties are named fields
operation().input(sharedProperties.Id).in.toState();

// @ts-expect-error root Source declarations are retired; source is field-local helpers
source(operations.ListUsers);
// @ts-expect-error Groups do not own a root sources registry
usersGroup.sources({});
// @ts-expect-error Source input must name a real operation input field
source.resolve(operations.GetUser).output().input("missing", source.value());
// @ts-expect-error field references must name real schema fields
users.User.field("banana");
// @ts-expect-error mutation is expressed through semantic helpers such as system/createOnly
field(sharedProperties.Id).mutation("system");
// @ts-expect-error storage is a Schema facet, not a SchemaDeclaration shortcut
schema({ id: field(sharedProperties.Id) }).storage("users");

field(sharedProperties.Count).query({ filter: ["greaterThan", "between"] });
// @ts-expect-error string-only query operator on a numeric property
field(sharedProperties.Count).query({ filter: ["contains"] });
// @ts-expect-error search is only available to string properties
field(sharedProperties.Count).query({ search: true });
field(sharedProperties.CreatedAt).query({ filter: ["before", "after"] });
// @ts-expect-error numeric comparison operator is not a temporal query operator
field(sharedProperties.CreatedAt).query({ filter: ["greaterThan"] });

const baseSchemas = usersGroup.schemas({
  Entity: schema({ id: field(sharedProperties.Id) }).abstract(),
});
const inheritedSchemas = usersGroup.schemas({
  NamedEntity: schema({ name: field(sharedProperties.Name) }).extends(
    baseSchemas.Entity,
  ),
});
inheritedSchemas.NamedEntity.field("id");
inheritedSchemas.NamedEntity.field("name");

const genericProperties = shared.properties({
  Page: property.generic.define((T) =>
    property.composite({ items: field(T).array() }),
  ),
});
const UserPage = property.generic.apply(genericProperties.Page, [users.User]);
shared.properties({ UserPage });
// @ts-expect-error generic application requires an explicit argument array
property.generic.apply(genericProperties.Page, users.User);

const IntervalPoint = shared.properties({
  IntervalPoint: property.temporal.instant().precision("millisecond"),
});
shared.properties({
  Window: property.temporal.interval(IntervalPoint.IntervalPoint),
  DateBeforeNow: property.temporal.date({
    range: { max: expressions.CurrentDate },
  }),
});

property.temporal.interval(
  // @ts-expect-error interval points must be registered temporal refs
  property.temporal.instant().precision("millisecond"),
);

const app = dryv.app({ name: "example" }).groups(shared, usersGroup);
void app;

const InvalidIntrinsicGeneric = () =>
  property.generic.define(() =>
    property.composite({
      // Direct intrinsics are valid composite fields, but cannot become a recursive
      // type-expression body when the generic is compiled.
      payload: field(unknown()),
    }),
  );
void InvalidIntrinsicGeneric;
