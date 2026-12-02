/** Compile the source phase before proof artifacts are generated. Runtime uses real generated files. */
declare module "#generated/proof" {
  export const guardPlan: import("#dryv-persistence/persistence.types").Plan;
  export const document: string;
  export const mongoDocument: string;
  export const mongoDigest: string;
  export const digest: string;
  export const planSchema: object;
  export const recordSchema: object;
  export const sql: { main: string; control: string; guard: string };
}
declare module "#dryv-execution/execution-plan" {
  export const executionCodec: import("#execution/execution.codec").ExecutionCodec;
  export const executionDigest: string;
  export const executionPlanDocument: string;
}
