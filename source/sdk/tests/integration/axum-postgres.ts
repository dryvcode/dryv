import { createHash, randomBytes } from "node:crypto";
import { cpSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
interface Table {
  name: string;
  namespace: string;
  schema_ref: string;
}
export interface Snapshot {
  store: string;
  tables?: Table[];
}
export interface Plan {
  id: string;
  before: Snapshot;
  after: Snapshot;
  ready: boolean;
  issues: string[];
  changes: { id: string; kind: string; intervention_required: boolean }[];
}

interface Release {
  steps: { sql: string; destructive: boolean; transactional: boolean }[];
}

interface Requests {
  plan: {
    store: string;
    before: Snapshot;
    observation: {
      database: string;
      tables?: (Omit<Table, "schema_ref"> & { has_rows: boolean })[];
    };
    interventions?: {
      change_id: string;
      instructions: string;
      generated_drop_check: true;
    }[];
    target: { content: string; format: "yaml" };
  };
  render: {
    plan: Plan;
    pack_content: string;
    resources: { source: string; content: string; digest: string }[];
  };
}

interface Responses {
  plan: Plan;
  render: Release;
}

export async function migrations<T extends keyof Requests>(
  action: T,
  input: Requests[T],
): Promise<Responses[T]> {
  const base = process.env.DRYV_API_URL ?? "http://127.0.0.1:8750";
  const response = await fetch(new URL("/v1/migrations/" + action, base), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw new Error(await response.text());
  return (await response.json()) as Responses[T];
}

async function initialMigration(ir: string): Promise<string> {
  const plan = await migrations("plan", {
    store: "main",
    before: { store: "main" },
    observation: { database: "postgres" },
    target: {
      content: readFileSync(ir, "utf8"),
      format: "yaml",
    },
  });
  if (!plan.ready) throw new Error(JSON.stringify(plan.issues));
  const release = await renderRelease(plan);
  if (
    !release.steps.length ||
    release.steps.some((step) => step.destructive || !step.transactional)
  ) {
    throw new Error("Expected an initial, transactional migration");
  }
  console.log(
    "Generated migration",
    plan.changes.map((item) => item.kind),
  );
  return release.steps.map((step) => step.sql).join("\n");
}

export async function renderRelease(plan: Plan): Promise<Release> {
  const pack = join(root, "packs/unit/persistence/postgres-migrations");
  const source = "migrations/up.sql.j2";
  const content = readFileSync(join(pack, source), "utf8");
  const release = await migrations("render", {
    plan,
    pack_content: readFileSync(join(pack, "dryv.pack.yaml"), "utf8"),
    resources: [
      {
        source,
        content,
        digest: "sha256:" + createHash("sha256").update(content).digest("hex"),
      },
    ],
  });
  return release;
}

interface PythonVariant {
  prepare: (project: string) => void;
  args: string[];
  cargoTarget: string;
}

/** Apply a real initial migration to an empty database and optionally exercise a generated app. */
export async function runPostgresFixture(
  fixture:
    | "axum-mixed"
    | "axum-temporal"
    | "axum-search"
    | "axum-workspaces"
    | "postgres-checks",
  inspect?: (
    sql: (statement: string) => string,
    project: string,
    container: string,
    connection: string,
  ) => void | Promise<void>,
  variant?: PythonVariant,
): Promise<void> {
  const work = mkdtempSync(join(tmpdir(), `dryv-${fixture}-`));
  const project = join(work, "project");
  const env = {
    ...process.env,
    XDG_STATE_HOME: join(work, "state"),
    ...(variant && {
      PATH: [
        join(root, "source/plugins/authoring/python/compiler/.venv/bin"),
        process.env.PATH,
      ].join(delimiter),
      CARGO_TARGET_DIR: variant.cargoTarget,
    }),
  };
  function run(
    cmd: string[],
    cwd: string = project,
    extra: Record<string, string> = {},
    stdin?: string,
  ): string {
    const result = Bun.spawnSync(cmd, {
      cwd,
      env: { ...env, ...extra },
      stderr: "inherit",
      stdin: stdin === undefined ? "ignore" : new TextEncoder().encode(stdin),
    });
    if (result.exitCode) {
      console.error(result.stdout.toString());
      throw new Error(`${cmd[0]} failed (${result.exitCode})`);
    }
    return result.stdout.toString().trim();
  }

  let container: string | undefined;
  try {
    cpSync(join(root, "source/sdk/tests/fixtures/projects", fixture), project, {
      recursive: true,
    });
    let ir = join(project, "dryv.ir.yaml");
    const app =
      fixture === "postgres-checks" ? undefined : join(project, "app");
    if (app) {
      cpSync(
        join(root, "packs/unit/backend/axum-backend"),
        join(project, "packs/axum"),
        { recursive: true },
      );
      if (fixture === "axum-mixed") {
        for (const [name, pack] of Object.entries({
          client: "clients/rust-client-sdk",
          entities: "persistence/seaorm-entities",
        })) {
          cpSync(join(root, "packs/unit", pack), join(project, "packs", name), {
            recursive: true,
          });
        }
      }
      if (fixture === "axum-search") {
        cpSync(
          join(root, "packs/unit/persistence/seaorm-entities"),
          join(project, "packs/entities"),
          { recursive: true },
        );
      }
      variant?.prepare(project);
      const cli = cliCommand();
      run([...cli, "trust", "--root", project, "--yes"], root);
      const dryv = (...args: string[]) => run([...cli, ...args, "--yes"]);
      if (variant) {
        console.log(dryv("ir", "build", "--out", "compiled"));
        ir = join(project, "compiled/dryv.ir.yaml");
      }
      console.log(dryv("generate"));
      if (variant) console.log(dryv("generate", "--check"));
    }
    const sql = await initialMigration(ir);
    if (app) run(["cargo", "build", "--quiet"], app);
    const password = randomBytes(24).toString("hex");
    container = run(
      [
        "docker",
        "run",
        "--rm",
        "-d",
        ...(app ? ["-p", "127.0.0.1::5432"] : []),
        "--tmpfs",
        "/var/lib/postgresql/data",
        "-e",
        "POSTGRES_PASSWORD",
        "postgres:17-alpine",
        ...(fixture === "axum-mixed"
          ? ["-c", "shared_preload_libraries=pg_stat_statements"]
          : []),
      ],
      project,
      { POSTGRES_PASSWORD: password },
    );
    for (let i = 0; i < 60; i++) {
      if (
        Bun.spawnSync([
          "docker",
          "exec",
          container,
          "pg_isready",
          "-h",
          "127.0.0.1",
          "-U",
          "postgres",
        ]).exitCode === 0
      )
        break;
      if (i === 59) throw new Error("Postgres did not start");
      await Bun.sleep(500);
    }
    run(
      [
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-X",
        "-U",
        "postgres",
        "-1",
        "-v",
        "ON_ERROR_STOP=1",
      ],
      project,
      {},
      sql,
    );
    let connection = "";
    if (app) {
      const port = run(["docker", "port", container, "5432/tcp"])
        .split(":")
        .at(-1);
      connection = `postgres://postgres:${password}@127.0.0.1:${port}/postgres`;
      console.log(
        run(["cargo", "run", "--quiet", "--", ...(variant?.args ?? [])], app, {
          DATABASE_URL: connection,
        }),
      );
    }
    const id = container;
    await inspect?.(
      (statement) =>
        run(
          [
            "docker",
            "exec",
            "-i",
            id,
            "psql",
            "-X",
            "-U",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
          ],
          project,
          {},
          statement,
        ),
      project,
      id,
      connection,
    );
  } finally {
    if (container)
      Bun.spawnSync(["docker", "rm", "-f", container], { stderr: "inherit" });
    rmSync(work, { recursive: true, force: true });
  }
}
