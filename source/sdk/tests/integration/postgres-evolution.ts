/** Disposable PostgreSQL catalog oracle and release client. No application SQL. */
import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";
import {
  migrations,
  type Plan,
  renderRelease,
  type Snapshot,
} from "./axum-postgres.ts";

// Low-level dialect observation. Compare every object in user schemas with
// a fresh installation before using its resolved structure as the observation.
const catalog = `
WITH relations AS (
 SELECT c.oid, n.nspname, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE c.relkind='r' AND n.nspname NOT IN ('information_schema','public') AND n.nspname !~ '^pg_'
)
SELECT nspname, relname, 'table', '' FROM relations
UNION ALL
SELECT r.nspname,r.relname,'column',json_build_array(a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid))::text
 FROM relations r JOIN pg_attribute a ON r.oid=a.attrelid LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
 WHERE a.attnum>0 AND NOT a.attisdropped
UNION ALL
SELECT r.nspname,r.relname,'constraint',
 -- PostgreSQL 18 exposes NOT NULL constraints. Their automatic name survives a column rename.
 CASE WHEN c.contype='n' THEN '' ELSE conname END || pg_get_constraintdef(c.oid)
 FROM relations r JOIN pg_constraint c ON c.conrelid=r.oid
UNION ALL
SELECT r.nspname,r.relname,'index',pg_get_indexdef(i.indexrelid)
 FROM relations r JOIN pg_index i ON i.indrelid=r.oid
ORDER BY 1,2,3,4;`;

function digest(value: string): string {
  return createHash("sha256").update(value).digest("hex");
}

export async function evolution(
  project: string,
  container: string,
  connection: string,
): Promise<void> {
  const ir = join(project, "dryv.ir.yaml");
  const original = readFileSync(ir, "utf8");
  const additive = original.replace(
    "      stage: { kind:",
    '      note: { kind: property, $ref: "#/properties/primitives/shelf.Code", nullable: true }\n      stage: { kind:',
  );
  const renamed = additive
    .replace('shelf.Ticket", field: label', 'shelf.Ticket", field: caption')
    .replace(
      "      label: { kind:",
      "      caption: { renamed_from: label, kind:",
    );
  const final = renamed.replace(
    "open: { value: started }",
    "open: { value: active }",
  );
  const bridge = final.replace(
    "        closed:",
    "        legacy: { value: started }\n        closed:",
  );
  const env = { ...process.env, XDG_STATE_HOME: join(project, "..", "state") };
  function run(
    cmd: string[],
    input?: string,
    database?: string,
    phase?: string,
  ) {
    const result = Bun.spawnSync(cmd, {
      cwd: project,
      env: { ...env, DATABASE_URL: database, MIGRATION_PHASE: phase },
      stdin: input === undefined ? "ignore" : new TextEncoder().encode(input),
    });
    if (result.exitCode) throw new Error(result.stderr.toString().slice(-1400));
    return result.stdout.toString().trim();
  }
  const docker = ["docker", "exec", "-i", container];
  const psql = (db: string, text: string) =>
    run(
      [
        ...docker,
        "psql",
        "-XAtq",
        "-1",
        "-U",
        "postgres",
        "-v",
        "ON_ERROR_STOP=1",
        "-d",
        db,
      ],
      text,
    );
  const observe = (db = "postgres") => psql(db, catalog);
  const check = (phase: string, features: string[] = [], fresh = false) => {
    const url = new URL(connection);
    if (fresh) url.pathname = "/reference";
    console.log(
      run(
        [
          "cargo",
          "run",
          "--bin",
          "test-axum-mixed",
          "--manifest-path",
          "app/Cargo.toml",
          "--quiet",
          ...features.flatMap((f) => ["--features", f]),
        ],
        undefined,
        url.toString(),
        phase,
      ),
    );
  };
  const target = (content: string) => ({ content, format: "yaml" as const });
  const clean = (content: string) =>
    migrations("plan", {
      store: "main",
      before: { store: "main" },
      observation: { database: "postgres" },
      target: target(content),
    });
  async function reference(content: string) {
    const initial = await clean(content);
    assert(initial.ready, initial.issues.join(", "));
    run([...docker, "dropdb", "-U", "postgres", "--if-exists", "reference"]);
    run([...docker, "createdb", "-U", "postgres", "reference"]);
    psql(
      "reference",
      (await renderRelease(initial)).steps.map((s) => s.sql).join("\n"),
    );
    return observe("reference");
  }
  const baseline = await clean(original);
  let expected = await reference(original);
  assert.equal(observe(), expected);
  console.log("Observed starting catalog", expected);
  check("seed");
  let before = baseline.after;
  function observation(snapshot: Snapshot) {
    assert(observe() === expected, "catalog drift");
    // Conservatively assume data in every table, including empty tables.
    return {
      database: "postgres",
      tables: snapshot.tables?.map(({ schema_ref, ...table }) => ({
        ...table,
        has_rows: true,
      })),
    };
  }
  const wrong = await migrations("plan", {
    store: "main",
    before: { store: "main" },
    observation: observation(before),
    target: target(original),
  });
  assert(
    !wrong.ready && wrong.issues.some((x) => x.includes("database drift")),
  );
  const ledger = join(project, "..", "applied.json");
  function apply(plan: Plan, text: string, checksum: string, next: string) {
    assert.equal(digest(text), checksum, "wrong checksum");
    if (plan.after && JSON.stringify(before) === JSON.stringify(plan.after)) {
      assert.equal(
        readFileSync(ledger, "utf8"),
        JSON.stringify({ id: plan.id, checksum }),
      );
      assert.equal(observe(), next);
      return;
    }
    assert.deepEqual(plan.before, before);
    assert.equal(observe(), expected);
    psql("postgres", text);
    assert.equal(observe(), next);
    writeFileSync(ledger, JSON.stringify({ id: plan.id, checksum }));
    expected = next;
    before = plan.after;
  }
  for (const phase of ["add", "rename", "bridge", "final"]) {
    const content =
      phase === "add"
        ? additive
        : phase === "rename"
          ? renamed
          : phase === "bridge"
            ? bridge
            : final;
    assert.notEqual(content, readFileSync(ir, "utf8"));
    const request = {
      store: "main",
      before,
      observation: observation(before),
      target: target(content),
    };
    let plan = await migrations("plan", request);
    if (!plan.ready) {
      console.log(phase, plan.issues);
      assert(phase === "bridge" || phase === "final");
      const removals = plan.changes.filter((c) => c.intervention_required);
      assert(removals.length === 1 && removals[0]?.kind === "drop-check");
      plan = await migrations("plan", {
        ...request,
        interventions: removals.map((c) => ({
          change_id: c.id,
          instructions:
            "Replace the reviewed stage constraint in this transaction",
          generated_drop_check: true as const,
        })),
      });
    }
    assert(plan.ready, plan.issues.join(", "));
    assert(plan.changes.length);
    const next = await reference(content);
    assert.notEqual(next, expected);
    const release = await renderRelease(plan);
    assert(release.steps.every((s) => s.transactional && !s.destructive));
    const text = release.steps.map((s) => s.sql).join("\n");
    const checksum = digest(text);
    assert.throws(() => apply(plan, text, "wrong", next), /wrong checksum/);
    if (phase === "add") {
      assert.throws(
        () => psql("postgres", text + "\n" + text),
        /already exists/,
      );
      assert.equal(observe(), expected);
    }
    if (phase === "rename") {
      const ambiguous = await migrations("plan", {
        ...request,
        target: target(content.replace("renamed_from: label, ", "")),
      });
      assert(
        !ambiguous.ready &&
          ambiguous.changes.some((c) => c.kind === "drop-column"),
      );
    }
    apply(plan, text, checksum, next);
    apply(plan, text, checksum, next);
    console.log(
      phase,
      plan.changes.map((c) => c.kind),
      checksum,
      digest(next),
    );
    writeFileSync(ir, content);
    run([...cliCommand(), "generate", "--yes"]);
    const features =
      phase === "add"
        ? []
        : phase === "bridge"
          ? ["renamed", "transition"]
          : ["renamed"];
    if (phase === "bridge") {
      // An immediate cutover before the typed backfill must roll back.
      const narrow = {
        store: "main",
        before,
        observation: observation(before),
        target: target(final),
      };
      const refusal = await migrations("plan", narrow);
      const approved = await migrations("plan", {
        ...narrow,
        interventions: refusal.changes
          .filter((c) => c.kind === "drop-check")
          .map((c) => ({
            change_id: c.id,
            instructions: "Verify incompatibility",
            generated_drop_check: true as const,
          })),
      });
      const unsafe = await renderRelease(approved);
      assert.throws(
        () => psql("postgres", unsafe.steps.map((s) => s.sql).join("\n")),
        /violated by some row/,
      );
      assert.equal(observe(), expected);
    }
    check(phase, features);
    if (phase === "add" || phase === "final") check("fresh", features, true);
  }
}
