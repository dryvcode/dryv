import type { TransactionOptions } from "#dryv-persistence/persistence.types";
import { randomUUID } from "node:crypto";
import type {
  Document,
  Entry,
  QueryConnection,
  Status,
  Table,
  TransactionConnection,
} from "./execution.types";
import { ExecutionCodec } from "./execution.codec";
const quote = (value: string) => '"' + value.replaceAll('"', '""') + '"';
function text(value: unknown): string {
  if (typeof value !== "string") throw new Error("Expected database text");
  return value;
}
function timestamp(value: unknown): string {
  return value instanceof Date ? value.toISOString() : text(value);
}
/** All database driver replies are decoded here, before entering execution semantics. */
export class Ledger {
  constructor(
    readonly connection: TransactionConnection,
    readonly namespace: string,
    readonly codec: ExecutionCodec,
    readonly application: string,
  ) {
    if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(namespace))
      throw new Error("Invalid explicitly declared execution namespace");
  }
  scope(): string {
    return "application='" + this.application.replaceAll("'", "''") + "'";
  }
  fields(payload: Document): [string | null, string | null] {
    switch (payload.kind) {
      case "job":
        return [payload.token ?? payload.recovery ?? null, payload.target];
      case "recovery":
        return [payload.run, payload.fork];
      case "token":
        return [payload.run, payload.step];
      case "run":
        return [payload.parent_token, payload.workflow];
      case "fork":
        return [payload.run, payload.step];
      case "wait":
        return [payload.run, payload.event];
      case "event":
        return [payload.plan_digest, payload.event];
      case "intake":
        return [payload.envelope.plan_digest, payload.envelope.event];
      default:
        return [null, null];
    }
  }
  async after(
    seconds: number,
    connection: QueryConnection = this.connection,
  ): Promise<string> {
    const raw: unknown = await connection.query(
      "SELECT clock_timestamp()+($1 * interval '1 second') AS now",
      [seconds],
    );
    if (
      !Array.isArray(raw) ||
      raw.length !== 1 ||
      raw[0] === null ||
      typeof raw[0] !== "object" ||
      !("now" in raw[0])
    )
      throw new Error("Invalid database clock");
    return timestamp(raw[0].now);
  }
  table(table: Table): string {
    return quote(this.namespace) + "." + quote(table);
  }
  async rows(
    connection: QueryConnection,
    statement: string,
    values: unknown[] = [],
  ): Promise<Entry[]> {
    const raw: unknown = await connection.query(statement, values);
    if (!Array.isArray(raw))
      throw new Error("Expected structured database rows");
    return raw.map((item: unknown) => {
      if (item === null || typeof item !== "object")
        throw new Error("Invalid ledger row");
      if (!("application" in item) || item.application !== this.application)
        throw new Error("Cross-application ledger row");
      if (!(
        "id" in item &&
        "payload" in item &&
        "status" in item &&
        "version" in item &&
        "due" in item &&
        "lease" in item &&
        "lease_until" in item &&
        "created" in item &&
        "updated" in item
      ))
        throw new Error("Incomplete ledger row");
      const status = text(item.status);
      if (
        ![
          "pending",
          "running",
          "waiting",
          "completed",
          "parked",
          "cancelled",
          "compensating",
          "compensated",
          "partially-compensated",
        ].includes(status)
      )
        throw new Error("Invalid durable status");
      const version = Number(item.version);
      if (!Number.isSafeInteger(version) || version < 0)
        throw new Error("Invalid durable fence");
      return {
        id: text(item.id),
        payload: this.codec.record(item.payload),
        status: status as Status,
        version,
        due: timestamp(item.due),
        lease: item.lease === null ? null : text(item.lease),
        lease_until:
          item.lease_until === null ? null : timestamp(item.lease_until),
        created: timestamp(item.created),
        updated: timestamp(item.updated),
      };
    });
  }
  async get(
    table: Table,
    id: string,
    connection: QueryConnection = this.connection,
    lock = false,
  ): Promise<Entry | undefined> {
    return (
      await this.rows(
        connection,
        `SELECT * FROM ${this.table(table)} WHERE ${this.scope()} AND id=$1${lock ? " FOR UPDATE" : ""}`,
        [id],
      )
    )[0];
  }
  async put(
    table: Table,
    id: string,
    payload: Document,
    status: Status = "pending",
    connection: QueryConnection = this.connection,
    due?: string,
  ): Promise<boolean> {
    this.codec.record(payload);
    return (
      (
        await this.rows(
          connection,
          `INSERT INTO ${this.table(table)} (id,payload,status,version,due,lease,lease_until,created,updated,application,scope,target) VALUES ($1,$2::jsonb,$3,0,COALESCE($4::timestamptz,clock_timestamp()),NULL,NULL,clock_timestamp(),clock_timestamp(),$5,$6,$7) ON CONFLICT(application,id) DO NOTHING RETURNING *`,
          [
            id,
            JSON.stringify(payload),
            status,
            due ?? null,
            this.application,
            ...this.fields(payload),
          ],
        )
      ).length === 1
    );
  }
  async save(
    table: Table,
    entry: Entry,
    connection: QueryConnection = this.connection,
  ): Promise<boolean> {
    this.codec.record(entry.payload);
    return (
      (
        await this.rows(
          connection,
          `UPDATE ${this.table(table)} SET payload=$2::jsonb,status=$3,version=version+1,due=$4::timestamptz,lease=$5,lease_until=$6::timestamptz,updated=clock_timestamp(),scope=$8,target=$9 WHERE ${this.scope()} AND id=$1 AND version=$7 RETURNING *`,
          [
            entry.id,
            JSON.stringify(entry.payload),
            entry.status,
            entry.due,
            entry.lease,
            entry.lease_until,
            entry.version,
            ...this.fields(entry.payload),
          ],
        )
      ).length === 1
    );
  }
  async list(
    table: Table,
    status: Status[],
    limit: number,
    connection: QueryConnection = this.connection,
  ): Promise<Entry[]> {
    return this.rows(
      connection,
      `SELECT * FROM ${this.table(table)} WHERE ${this.scope()} AND status=ANY($1::text[]) ORDER BY created,id LIMIT $2`,
      [status, limit],
    );
  }
  async claim(
    table: "outbox" | "jobs",
    id: string | null,
    seconds: number,
    excluded: readonly string[] = [],
  ): Promise<Entry | undefined> {
    const lease = randomUUID();
    return (
      await this.rows(
        this.connection,
        `UPDATE ${this.table(table)} SET status='running',lease=$1,lease_until=clock_timestamp()+($2 * interval '1 second'),version=version+1,updated=clock_timestamp() WHERE ${this.scope()} AND id=(SELECT id FROM ${this.table(table)} WHERE ${this.scope()} AND ($3::text IS NULL OR id=$3) AND NOT (id=ANY($4::text[])) AND ((status='pending' AND due<=clock_timestamp()) OR (status='running' AND lease_until<=clock_timestamp())) ORDER BY due,id FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *`,
        [lease, seconds, id, [...excluded]],
      )
    )[0];
  }
  async heartbeat(
    table: "jobs" | "outbox",
    id: string,
    lease: string,
    seconds: number,
  ): Promise<boolean> {
    return (
      (
        await this.rows(
          this.connection,
          `UPDATE ${this.table(table)} SET lease_until=clock_timestamp()+($3 * interval '1 second'),updated=clock_timestamp() WHERE ${this.scope()} AND id=$1 AND lease=$2 AND status='running' RETURNING *`,
          [id, lease, seconds],
        )
      ).length === 1
    );
  }
  transaction<T>(
    work: (connection: QueryConnection) => Promise<T>,
    options?: TransactionOptions,
  ): Promise<T> {
    return this.connection.transaction(work, options);
  }
}
