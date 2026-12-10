// The whole todo application, described once. Dryv turns this file into:
//   _generated/api  Pydantic models, abstract services and FastAPI routers
//   _generated/db   the SQLite schema
//   _generated/web  Zod schemas and a typed fetch client

// The authoring SDK. Importing it generates nothing; the declarations below do.
import {
  body,
  dryv,
  failure,
  field,
  http,
  operation,
  path,
  projection,
  property,
  queryObject,
  relation,
  respond,
  schema,
  storage,
} from "@dryvcode/author";

// A group is a namespace for declarations. Its name prefixes every generated
// service, for example `TodoTasksService`.
const todo = dryv.group({ name: "todo" });

// ---------------------------------------------------------------------------
// Reusable values: each rule is written once and enforced by server and browser.
// ---------------------------------------------------------------------------

// Registering returns references that the schemas below use. Each entry becomes
// a type in `_generated/api/models` and a Zod schema in `_generated/web/schemas`.
const values = todo.properties({
  // A UUID in text form; used for every primary and foreign key.
  Id: property.string.uuid(),
  // A project's name: 1 to 60 characters, validated on both sides.
  ProjectName: property
    .string()
    .length({ min: 1, max: 60 })
    .description("Short name of a project."),
  // What has to be done: 1 to 120 characters, validated on both sides.
  Title: property
    .string()
    .length({ min: 1, max: 120 })
    .description("What has to be done."),
  // A calendar date without a time, written as YYYY-MM-DD.
  Day: property.temporal.date(),
  // An enum: a Python StrEnum, a Zod enum and a SQL CHECK constraint.
  Status: property.enum(["open", "done"]),
  // A second enum, used for sorting and for the coloured labels on the page.
  Priority: property.enum(["low", "medium", "high"]),
});

// ---------------------------------------------------------------------------
// Stored data: a schema with a storage facet becomes a SQLite table.
// ---------------------------------------------------------------------------

// A project groups tasks.
const { Project } = todo.schemas({
  Project: schema({
    // `.system()` means the server assigns it, so create requests cannot set it.
    id: field(values.Id).system(),
    // Required: the key must be present and must not be null. SQL: NOT NULL.
    name: field(values.ProjectName),
  })
    // Becomes the docstring of the generated model.
    .description("A named list of tasks.")
    // Table `projects`, with `id` as primary key.
    .facets({ storage: storage("projects").primaryKey("id") }),
});

// A task belongs to exactly one project.
const { Task } = todo.schemas({
  Task: schema({
    // Server-assigned identifier.
    id: field(values.Id).system(),
    // The relation becomes a foreign key; deleting a project deletes its tasks.
    projectId: field(values.Id).relation({
      // The column this one points at.
      target: Project.field("id"),
      // Many tasks to one project.
      cardinality: relation.manyToOne(),
      // SQL: ON DELETE CASCADE.
      onDelete: relation.cascade(),
    }),
    // Required text.
    title: field(values.Title),
    // Defaults to "open" in the model and in the table.
    status: field(values.Status).default("open"),
    // Defaults to "medium", so a client may leave it out.
    priority: field(values.Priority).default("medium"),
    // Nullable: the key is always present in responses, but may be null.
    startOn: field(values.Day).nullable(),
    // Also nullable: a task need not have a due date.
    dueOn: field(values.Day).nullable(),
  })
    // Becomes the docstring of the generated model.
    .description("Something to do, inside a project.")
    // An invariant: a rule across fields, checked by Pydantic, Zod and a SQL
    // CHECK. It is skipped while either date is null.
    .rule(todo, "StartsBeforeDue", (task) => task.startOn.lte(task.dueOn), {
      // The message shown when the rule is broken.
      message: "The start date must not be after the due date.",
    })
    // Table `tasks`, with a primary key and an index for listing by project.
    .facets({
      storage: storage("tasks").primaryKey("id").index("projectId"),
    }),
});

// ---------------------------------------------------------------------------
// Request shapes: projections reuse fields, so their rules cannot drift.
// ---------------------------------------------------------------------------

// What a client sends to create a project: just the name.
const { ProjectCreate } = todo.schemas({
  ProjectCreate: schema({}).projection(
    // "create" leaves out server-assigned fields; `pick` lists the rest.
    projection(Project).purpose("create").pick("name"),
  ),
});

// What a client sends to create a task. A projection inherits the source's
// invariants, so a start date after the due date is refused here as well.
const { TaskCreate } = todo.schemas({
  TaskCreate: schema({}).projection(
    projection(Task)
      // A creation request.
      .purpose("create")
      // New tasks are always open, so `status` is not accepted.
      .pick("projectId", "title", "priority", "startOn", "dueOn")
      // Optional means the key may be absent. That is separate from nullable:
      // the dates may be absent or null, `priority` may be absent but not null.
      .usage({
        priority: { optional: true },
        startOn: { optional: true },
        dueOn: { optional: true },
      }),
  ),
});

// What a client sends to change a task: any subset of the editable fields.
const { TaskUpdate } = todo.schemas({
  TaskUpdate: schema({}).projection(
    projection(Task)
      // An edit request.
      .purpose("edit")
      // `projectId` is not listed: a task cannot move to another project.
      .pick("title", "status", "priority", "startOn", "dueOn")
      // Everything is optional. Absent means "leave it"; a null date clears it.
      .usage({
        title: { optional: true },
        status: { optional: true },
        priority: { optional: true },
        startOn: { optional: true },
        dueOn: { optional: true },
      }),
  ),
});

// The query string of "list tasks": one project, optionally one status.
const { TaskFilter } = todo.schemas({
  TaskFilter: schema({
    // Required: `?projectId=...`.
    projectId: field(values.Id),
    // Optional: `&status=open` or `&status=done`.
    status: field(values.Status).optional(),
  }),
});

// ---------------------------------------------------------------------------
// Failures: errors that are part of the contract.
// ---------------------------------------------------------------------------

// Becomes the `NotFound` exception in Python and a typed error in the client.
const { NotFound } = todo.failures({
  NotFound: failure("NOT_FOUND").description("Nothing has that id."),
});

// ---------------------------------------------------------------------------
// Operations: each becomes a service method, a route and a client function.
// ---------------------------------------------------------------------------

// A feature groups operations into one abstract service and one router.
const projects = todo.feature("Projects");
// The second feature: generated as `TodoTasksService`.
const tasks = todo.feature("Tasks");

// GET /api/projects: no input, a list of projects.
const ListProjects = projects.operation(
  "ListProjects",
  operation()
    // The generated method's docstring.
    .description("All projects, by name.")
    // `array: true` makes the output a list.
    .output(Project, { array: true })
    // The HTTP binding; without one no route or client function is generated.
    .facets(({ output }) => ({
      // The list is sent with status 200.
      http: http("GET", "/projects").output(output, respond(200)),
    })),
);

// POST /api/projects: the JSON body is a ProjectCreate.
const CreateProject = projects.operation(
  "CreateProject",
  operation()
    // The generated method's docstring.
    .description("Create a project.")
    // The single input.
    .input(ProjectCreate)
    // The created record.
    .output(Project)
    // Map the ports to HTTP.
    .facets(({ input, output }) => ({
      http: http("POST", "/projects")
        // The whole input is the request body.
        .input(input, body())
        // 201 Created.
        .output(output, respond(201)),
    })),
);

// GET /api/tasks?projectId=...&status=...
const ListTasks = tasks.operation(
  "ListTasks",
  operation()
    // The generated method's docstring.
    .description("The tasks of one project, optionally filtered by status.")
    // The filter schema is the input.
    .input(TaskFilter)
    // A list of tasks.
    .output(Task, { array: true })
    // The contract's one failure: the project does not exist.
    .failures(NotFound)
    // Map the ports to HTTP.
    .facets(({ input, output }) => ({
      http: http("GET", "/tasks")
        // Each field of the filter is a query parameter.
        .input(input, queryObject())
        // 200 with the list.
        .output(output, respond(200))
        // NotFound answers with status 404.
        .failure(NotFound, 404),
    })),
);

// POST /api/tasks: the body is a TaskCreate.
const CreateTask = tasks.operation(
  "CreateTask",
  operation()
    // The generated method's docstring.
    .description("Add a task to a project.")
    // The request body.
    .input(TaskCreate)
    // The created task.
    .output(Task)
    // The project may not exist.
    .failures(NotFound)
    // Map the ports to HTTP.
    .facets(({ input, output }) => ({
      http: http("POST", "/tasks")
        // The whole input is the request body.
        .input(input, body())
        // 201 Created.
        .output(output, respond(201))
        // 404 when the project is missing.
        .failure(NotFound, 404),
    })),
);

// PATCH /api/tasks/{id}: used to complete, reopen or edit a task.
const UpdateTask = tasks.operation(
  "UpdateTask",
  operation()
    // The generated method's docstring.
    .description("Change some fields of a task, for example mark it done.")
    // Two named inputs: which task, and what to change.
    .input({ id: values.Id, changes: TaskUpdate })
    // The task after the change.
    .output(Task)
    // The task may not exist.
    .failures(NotFound)
    // Map the ports to HTTP.
    .facets(({ input, output }) => ({
      http: http("PATCH", "/tasks/{id}")
        // `id` fills `{id}` in the path.
        .input(input.id, path())
        // `changes` is sent in the body as `{"changes": {...}}`.
        .input(input.changes, body())
        // 200 with the updated task.
        .output(output, respond(200))
        // 404 when the task is missing.
        .failure(NotFound, 404),
    })),
);

// DELETE /api/tasks/{id}: no output, so the route answers 204.
const DeleteTask = tasks.operation(
  "DeleteTask",
  operation()
    // The generated method's docstring.
    .description("Delete a task.")
    // Only the id is needed.
    .input({ id: values.Id })
    // The task may not exist.
    .failures(NotFound)
    // Map the ports to HTTP.
    .facets(({ input }) => ({
      http: http("DELETE", "/tasks/{id}")
        // `id` fills `{id}` in the path.
        .input(input.id, path())
        // 404 when the task is missing.
        .failure(NotFound, 404),
    })),
);

// ---------------------------------------------------------------------------
// The application: what is served, and under which address.
// ---------------------------------------------------------------------------

// The default export is what Dryv compiles.
export default dryv
  // The application's name.
  .app({ name: "todo", description: "A small todo application." })
  // The declarations it is made of.
  .groups(todo)
  // Every route starts with /api, leaving "/" free for the web page.
  .facets({ http: { root: "/api" } })
  // The operations this application serves.
  .provides(
    ListProjects,
    CreateProject,
    ListTasks,
    CreateTask,
    UpdateTask,
    DeleteTask,
  );
