import {
  body,
  dryv,
  field,
  http,
  operation,
  outputFrom,
  part,
  path,
  policy,
  projection,
  property,
  queryObject,
  respond,
  schema,
  storage,
  surface,
  theme,
  themeMode,
  token,
  view,
} from "@dryvcode/author";

const core = dryv.group({ name: "core" });
const values = core.properties({
  UserId: property.string.uuid(),
  ExternalCustomerId: property.string.uuid(),
  DisplayName: property.string(),
  Timestamp: property.string(),
  Count: property.number.integer({ range: { min: 0 } }),
  UserStatus: property.enum({ active: "active", suspended: "suspended" }),
});
const userManagement = core.feature("UserManagement");

const stored = userManagement.schemas({
  UserProfile: schema({
    id: field(values.UserId)
      .system()
      .query({ filter: ["equal"] }),
    externalCustomerId: field(values.ExternalCustomerId).query({
      filter: ["equal"],
    }),
    displayName: field(values.DisplayName).query({ filter: ["equal"] }),
    status: field(values.UserStatus).optional(),
    createdAt: field(values.Timestamp)
      .system()
      .query({ filter: ["equal"] }),
  })
    .role("entity")
    .facets({ storage: storage("UserStore").primaryKey("id") }),
});

const users = userManagement.schemas({
  UserRead: schema({}).projection(
    projection(stored.UserProfile)
      .read()
      .pick("id", "externalCustomerId", "displayName", "status", "createdAt"),
  ),
  CreateUserRequest: schema({}).projection(
    projection(stored.UserProfile)
      .create()
      .pick("externalCustomerId", "displayName", "status"),
  ),
  UpdateUserRequest: schema({}).projection(
    projection(stored.UserProfile).edit().pick("displayName", "status"),
  ),
  UserQuery: schema({}).projection(
    projection(stored.UserProfile)
      .query()
      .pick("id", "displayName", "externalCustomerId", "createdAt")
      .rename({ id: "userId" })
      .usage({
        userId: { optional: true },
        displayName: { optional: true },
        externalCustomerId: { optional: true },
        createdAt: { optional: true },
      }),
  ),
  UserPage: schema({
    items: field(stored.UserProfile).array(),
    total: field(values.Count),
  }).role("response"),
});

const policies = userManagement.policies({
  CurrentUser: policy()
    .role("authentication")
    .provides({ userId: values.UserId }),
});

const CreateUser = operation()
  .role("create")
  .input(users.CreateUserRequest)
  .output(users.UserRead);
const GetUser = operation()
  .role("detail")
  .input({ id: values.UserId })
  .output(users.UserRead)
  .requires(policies.CurrentUser)
  .scope({
    target: stored.UserProfile.field("id"),
    source: { policy: policies.CurrentUser, name: "userId" },
  });
const ListUsers = operation()
  .role("list")
  .input(users.UserQuery)
  .output(users.UserPage)
  .requires(policies.CurrentUser)
  .scope({
    target: stored.UserProfile.field("id"),
    source: { policy: policies.CurrentUser, name: "userId" },
  });
const UpdateUser = operation()
  .role("update")
  .input({ id: values.UserId, update: users.UpdateUserRequest })
  .output(users.UserRead)
  .requires(policies.CurrentUser)
  .scope({
    target: stored.UserProfile.field("id"),
    source: { policy: policies.CurrentUser, name: "userId" },
  });
const DeleteUser = operation()
  .role("delete")
  .input({ id: values.UserId })
  .requires(policies.CurrentUser)
  .scope({
    target: stored.UserProfile.field("id"),
    source: { policy: policies.CurrentUser, name: "userId" },
  });

CreateUser.facets({
  http: http("POST", "/users")
    .input(CreateUser.in, body())
    .output(CreateUser.out, respond(201)),
});
GetUser.facets({
  http: http("GET", "/users/{id}")
    .input(GetUser.in.id, path("id"))
    .output(GetUser.out, respond(200)),
});
ListUsers.facets({
  http: http("GET", "/users")
    .input(ListUsers.in, queryObject())
    .output(ListUsers.out, respond(200)),
});
UpdateUser.facets({
  http: http("PATCH", "/users/{id}")
    .input(UpdateUser.in.id, path("id"))
    .input(UpdateUser.in.update, body())
    .output(UpdateUser.out, respond(200)),
});
DeleteUser.facets({
  http: http("DELETE", "/users/{id}").input(DeleteUser.in.id, path("id")),
});
const operations = userManagement.operations({
  CreateUser,
  DeleteUser,
  GetUser,
  ListUsers,
  UpdateUser,
});

const surfaces = core.surfaces({ Web: surface.web() });
const userList = view()
  .role("list")
  .parts({
    users: part.present(outputFrom(operations.ListUsers.out, ["items"])),
  })
  .presentation("web", surfaces.Web);
const views = userManagement.views({ UserList: userList });

const tokens = {
  contentPrimary: token.color("#18231d"),
  contentInverse: token.color("#ffffff"),
  surfaceBackground: token.color("#ffffff"),
  surfaceElevated: token.color("#f7f8f7"),
  actionPrimary: token.color("#286b4d"),
  actionDanger: token.color("#a33131"),
  borderDefault: token.color("#d4dad6"),
  focusIndicator: token.color("#286b4d"),
  radiusCard: token.dimension(8),
};
const coreTheme = core.themes({
  Core: theme(
    tokens,
    {
      "content.primary": "contentPrimary",
      "content.inverse": "contentInverse",
      "surface.background": "surfaceBackground",
      "surface.elevated": "surfaceElevated",
      "action.primary": "actionPrimary",
      "action.danger": "actionDanger",
      "border.default": "borderDefault",
      "focus.indicator": "focusIndicator",
    },
    {
      light: themeMode(
        { "action.primary": "actionPrimary" },
        { color_scheme: "light" },
      ),
      dark: themeMode(
        { "surface.background": "contentPrimary" },
        { color_scheme: "dark" },
      ),
    },
  ),
});

export default dryv
  .app({ name: "coreJourney" })
  .groups(core)
  .facets({ http: { root: "/api" } })
  .surfaces(surfaces.Web)
  .theme(coreTheme.Core)
  .destination("users", views.UserList);
