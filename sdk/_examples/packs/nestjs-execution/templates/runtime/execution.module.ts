import { Module, type DynamicModule } from "@nestjs/common";
import { PersistenceRuntime } from "#dryv-persistence/persistence.runtime";
import {
  executionCodec,
  executionDigest,
  executionPlanDocument,
} from "#dryv-execution/execution-plan";
import { DurableExecution } from "./execution.runtime";
import { ExecutionWorker } from "./execution.worker";
import type {
  ExternalHandler,
  PolicyAdapter,
  RedisCommands,
  TransactionConnection,
  WorkerOptions,
} from "./execution.types";
export interface ExecutionModuleOptions {
  connections: ReadonlyMap<string, TransactionConnection>;
  policies: PolicyAdapter;
  external: ReadonlyMap<string, ExternalHandler>;
  persistence: PersistenceRuntime;
  redis: RedisCommands;
  worker: WorkerOptions;
}
/** Database infrastructure is migrated beforehand; registration only stores the immutable plan. */
@Module({})
export class ExecutionModule {
  static register(options: ExecutionModuleOptions): DynamicModule {
    const execution = new DurableExecution(
      executionCodec,
      executionDigest,
      executionPlanDocument,
      options.connections,
      options.policies,
      options.external,
      options.persistence,
    );
    return {
      module: ExecutionModule,
      providers: [
        {
          provide: DurableExecution,
          useFactory: async () => {
            await execution.register();
            return execution;
          },
        },
        {
          provide: PersistenceRuntime,
          useFactory: () =>
            new PersistenceRuntime(
              options.persistence.connection,
              options.persistence.cache,
              options.persistence.snake,
              execution,
            ),
        },
        {
          provide: ExecutionWorker,
          useFactory: () =>
            new ExecutionWorker(execution, options.redis, options.worker),
        },
      ],
      exports: [DurableExecution, PersistenceRuntime, ExecutionWorker],
    };
  }
}
