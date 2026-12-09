import type { DataSource, EntityManager, QueryResult } from "typeorm";
import type {
  QueryConnection,
  TransactionConnection,
  TransactionOptions,
} from "./persistence.types";
/** Structured results avoid TypeORM's different SELECT/UPDATE/DELETE raw tuples. */
function managerConnection(manager: EntityManager): QueryConnection {
  const savepointName = (name: string): string => {
    if (!/^dryv_sp_[0-9]+$/.test(name))
      throw new Error("Invalid generated savepoint identity");
    return name;
  };
  return {
    async savepoint(name) {
      await manager.query(`SAVEPOINT ${savepointName(name)}`);
    },
    async rollbackToSavepoint(name) {
      await manager.query(`ROLLBACK TO SAVEPOINT ${savepointName(name)}`);
    },
    async releaseSavepoint(name) {
      await manager.query(`RELEASE SAVEPOINT ${savepointName(name)}`);
    },
    async query(sql, parameters = []) {
      if (!manager.queryRunner)
        throw new Error("Expected a transaction-owned query runner");
      const result: QueryResult = await manager.queryRunner.query(
        sql,
        parameters,
        true,
      );
      const records: unknown = result.records;
      return records;
    },
  };
}
export class TypeOrmConnection implements TransactionConnection {
  constructor(private readonly source: DataSource) {}
  async query(sql: string, parameters: unknown[] = []): Promise<unknown> {
    const runner = this.source.createQueryRunner();
    try {
      const result: QueryResult = await runner.query(sql, parameters, true);
      const records: unknown = result.records;
      return records;
    } finally {
      await runner.release();
    }
  }
  transaction<T>(
    work: (manager: QueryConnection) => Promise<T>,
    options: TransactionOptions = {},
  ): Promise<T> {
    const isolation =
      options.isolation === "serializable"
        ? "SERIALIZABLE"
        : options.isolation === "repeatable-read" ||
            options.isolation === "snapshot"
          ? "REPEATABLE READ"
          : "READ COMMITTED";
    return this.source.transaction(isolation, async (manager) => {
      const connection = managerConnection(manager);
      if (options.readOnly) await connection.query("SET TRANSACTION READ ONLY");
      if (options.timeoutSeconds != null)
        await connection.query(
          "SELECT set_config('statement_timeout',$1,true)",
          [String(options.timeoutSeconds * 1000)],
        );
      return work(connection);
    });
  }
}
