// Calls every generated client function against a running server, as the page
// does. Run by tests/test_client.py, which passes the server's address.
import {
  createProject,
  createTask,
  deleteTask,
  listProjects,
  listTasks,
  updateTask,
} from "#root/_generated/web/client/index.ts";

declare const process: { readonly argv: readonly string[] };

const api = { baseUrl: process.argv[2] ?? "" };

function check(condition: boolean, what: string): asserts condition {
  if (!condition) throw new Error(`Failed: ${what}`);
}

const project = await createProject(api, { name: "From the client" });
check(project.ok && project.status === 201, "create a project");
const projectId = project.data.id;

const projects = await listProjects(api);
check(projects.ok && projects.data.length === 1, "list projects");

const task = await createTask(api, {
  projectId,
  title: "Try the client",
  dueOn: "2027-01-31",
});
check(task.ok && task.data.priority === "medium", "create a task");
const id = task.data.id;

const updated = await updateTask(api, { id, changes: { status: "done" } });
check(updated.ok && updated.data.status === "done", "complete a task");
check(updated.ok && updated.data.dueOn === "2027-01-31", "keep other fields");

const done = await listTasks(api, { projectId, status: "done" });
check(done.ok && done.data.length === 1, "filter by status");
const open = await listTasks(api, { projectId, status: "open" });
check(open.ok && open.data.length === 0, "filter out the other status");

const deleted = await deleteTask(api, { id });
check(deleted.ok && deleted.status === 204, "delete a task");

const missing = await deleteTask(api, { id });
check(
  !missing.ok &&
    missing.error.kind === "failure" &&
    missing.error.failure === "not_found",
  "report the declared failure",
);

const invalid = await createProject(api, { name: "" });
check(
  !invalid.ok && invalid.error.kind === "http" && invalid.error.status === 422,
  "report a validation error",
);
