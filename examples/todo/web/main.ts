// The page. Requests and validation come from the generated code; this file only
// moves data between it and the HTML.

// Generated from the operations: one typed function each.
import {
  createProject,
  createTask,
  deleteTask,
  listProjects,
  listTasks,
  updateTask,
  type ApiResult,
  type ClientOptions,
  type Failure,
} from "#root/_generated/web/client/index.ts";
// Generated from the schemas: the same rules the server enforces.
import {
  ProjectCreateSchema,
  StatusSchema,
  TaskCreateSchema,
  type Project,
  type Status,
  type Task,
} from "#root/_generated/web/schemas/index.ts";

// The page and the API share an origin.
const api: ClientOptions = { baseUrl: "" };

let projects: Project[] = [];
let selected: string | undefined;
let filter: Status | undefined;

function find<T extends Element>(selector: string): T {
  const element = document.querySelector<T>(selector);
  if (!element) throw new Error(`The page has no ${selector}`);
  return element;
}

function create<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text = "",
  className = "",
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  // textContent, never innerHTML: titles are whatever people typed.
  element.textContent = text;
  element.className = className;
  return element;
}

const message = find<HTMLElement>("#message");

/** The data of a successful call; otherwise an error with a readable message. */
async function unwrap<Data>(
  call: Promise<ApiResult<Data, Failure<string, number>>>,
): Promise<Data> {
  const result = await call;
  if (result.ok) return result.data;
  throw new Error(describe(result.error.body, result.error.status));
}

/** Declared failures carry `detail.message`; validation errors a list. */
function describe(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  if (Array.isArray(detail))
    return detail.map((item: { msg?: string }) => item.msg).join(" ");
  const text = (detail as { message?: string } | undefined)?.message;
  return text ?? `The request failed with status ${status}.`;
}

/** Run an action, showing anything that goes wrong at the top of the page. */
async function attempt(action: () => Promise<void>): Promise<void> {
  message.textContent = "";
  try {
    await action();
  } catch (error) {
    message.textContent =
      error instanceof Error ? error.message : String(error);
  }
}

interface Issue {
  readonly path: readonly PropertyKey[];
  readonly message: string;
}

/** Put each validation message under the field it is about. */
function showErrors(form: HTMLFormElement, issues: readonly Issue[]): void {
  for (const slot of form.querySelectorAll<HTMLElement>("[data-error]")) {
    const name = slot.dataset.error;
    const messages = issues
      // A rule across fields has no path; it is about the dates.
      .filter((issue) => (issue.path[0] ?? "dueOn") === name)
      .map((issue) => issue.message);
    slot.textContent = [...new Set(messages)].join(" ");
  }
}

/** What was typed, leaving out empty boxes so optional fields stay absent. */
function values(form: HTMLFormElement): Record<string, string> {
  const entries: Record<string, string> = {};
  for (const [name, value] of new FormData(form))
    if (typeof value === "string" && value.trim() !== "")
      entries[name] = value.trim();
  return entries;
}

function renderProjects(): void {
  find("#projects").replaceChildren(
    ...projects.map((project) => {
      const button = create("button", project.name);
      button.type = "button";
      button.setAttribute("aria-current", String(project.id === selected));
      button.addEventListener("click", () => {
        void attempt(() => select(project.id));
      });
      const item = create("li");
      item.append(button);
      return item;
    }),
  );
  find<HTMLElement>("#board").hidden = selected === undefined;
  find("#project-name").textContent =
    projects.find((project) => project.id === selected)?.name ?? "Tasks";
}

function renderTask(task: Task): HTMLLIElement {
  const item = create("li", "", `task ${task.status}`);
  const done = create("input");
  done.type = "checkbox";
  done.checked = task.status === "done";
  done.setAttribute("aria-label", `Done: ${task.title}`);
  done.addEventListener("change", () => {
    void attempt(async () => {
      await unwrap(
        updateTask(api, {
          id: task.id,
          // Only what changes is sent.
          changes: { status: done.checked ? "done" : "open" },
        }),
      );
      await loadTasks();
    });
  });
  const remove = create("button", "Delete");
  remove.type = "button";
  remove.setAttribute("aria-label", `Delete: ${task.title}`);
  remove.addEventListener("click", () => {
    void attempt(async () => {
      await unwrap(deleteTask(api, { id: task.id }));
      await loadTasks();
    });
  });
  const dates = [
    task.startOn ? `from ${task.startOn}` : "",
    task.dueOn ? `due ${task.dueOn}` : "",
  ];
  item.append(
    done,
    create("span", task.title, "title"),
    create("span", dates.filter(Boolean).join(" · "), "dates"),
    create("span", task.priority, `badge ${task.priority}`),
    remove,
  );
  return item;
}

async function loadTasks(): Promise<void> {
  if (selected === undefined) return;
  const tasks = await unwrap(
    listTasks(api, {
      projectId: selected,
      ...(filter ? { status: filter } : {}),
    }),
  );
  find("#tasks").replaceChildren(
    ...(tasks.length > 0
      ? tasks.map(renderTask)
      : [create("li", "No tasks here yet.", "empty")]),
  );
}

async function select(projectId: string): Promise<void> {
  selected = projectId;
  renderProjects();
  await loadTasks();
}

async function loadProjects(): Promise<void> {
  projects = await unwrap(listProjects(api));
  selected ??= projects[0]?.id;
  renderProjects();
  await loadTasks();
}

const projectForm = find<HTMLFormElement>("#project-form");
projectForm.addEventListener("submit", (event) => {
  event.preventDefault();
  // Validate in the browser first, with the generated schema.
  const parsed = ProjectCreateSchema.safeParse({
    name: "",
    ...values(projectForm),
  });
  showErrors(projectForm, parsed.success ? [] : parsed.error.issues);
  if (!parsed.success) return;
  void attempt(async () => {
    const project = await unwrap(createProject(api, parsed.data));
    projectForm.reset();
    selected = project.id;
    await loadProjects();
  });
});

const taskForm = find<HTMLFormElement>("#task-form");
taskForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const parsed = TaskCreateSchema.safeParse({
    projectId: selected,
    title: "",
    ...values(taskForm),
  });
  showErrors(taskForm, parsed.success ? [] : parsed.error.issues);
  if (!parsed.success) return;
  void attempt(async () => {
    await unwrap(createTask(api, parsed.data));
    taskForm.reset();
    await loadTasks();
  });
});

const filters = find<HTMLElement>("#filters");
filters.addEventListener("click", (event) => {
  const button = (event.target as HTMLElement).closest("button");
  if (!button) return;
  // The empty value of "All" is not a status, so it clears the filter.
  filter = StatusSchema.safeParse(button.dataset.status).data;
  for (const other of filters.querySelectorAll("button"))
    other.setAttribute("aria-pressed", String(other === button));
  void attempt(loadTasks);
});

void attempt(loadProjects);
