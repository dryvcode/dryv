import {
  dryv,
  failure,
  http,
  interval,
  operation,
  rpc,
  schedule,
  websocket,
  xml,
} from "@dryvcode/author";
const domain = dryv.group({ name: "facetmetadata" });
const failures = domain.failures({
  Unavailable: failure("SERVICE_UNAVAILABLE"),
});
const operations = domain.feature("Endpoints").operations({
  Run: operation()
    .failures(failures.Unavailable)
    .facets({
      http: http("POST", "/run")
        .description("Run the task")
        .failure(failures.Unavailable, 503, xml()),
      websocket: websocket("/run").description("Task messages"),
      rpc: rpc("run").description("Run over RPC"),
      schedule: schedule(interval(60)).description("Every minute"),
    }),
});
export default dryv
  .app({ name: "facetmetadata" })
  .groups(domain)
  .provides(operations.Run);
