import {
  bearerCredential,
  cookieCredential,
  dryv,
  empty,
  field,
  http,
  jsonLines,
  jsonSeq,
  operation,
  problem,
  property,
  respond,
  schema,
} from "@dryvcode/author";

const g = dryv.group({ name: "edge" });
const sessions = g.feature("Sessions");
const v = g.properties({
  Token: property.string(),
  Scan: property.file(["application/pdf"], { maxBytes: 1000 }),
});
const Result = schema({
  session: field(v.Token).optional(),
  device: field(v.Token).optional(),
  hidden: field(v.Token).optional(),
});
const s = g.schemas({ Result });
g.properties({ Payload: property.json(s.Result.ref()) });
const session = cookieCredential("session", { maxAge: 60 });
sessions.operations({
  SignIn: operation()
    .output(s.Result)
    .facets((o) => ({
      http: http("POST", "/sign-in")
        .output(o.output, respond(200).exclude("hidden"))
        .auth(session, bearerCredential())
        .issue(session, "session")
        .issue(cookieCredential("device", { maxAge: 86400 }), "device")
        .clear(cookieCredential("pending"))
        .anyOrigin(),
    })),
  Tail: (() => {
    const tail = operation().output(v.Token);
    return tail.streams(tail.out).facets((o) => ({
      http: http("GET", "/tail").output(o.output, respond(200, jsonLines())),
    }));
  })(),
  Report: operation()
    .output(v.Token)
    .facets((o) => ({
      http: http("GET", "/report").output(
        o.output,
        respond(200, jsonSeq(), problem()),
      ),
    })),
  Drop: operation()
    .output(v.Token)
    .facets((o) => ({
      http: http("DELETE", "/drop").output(o.output, empty()),
    })),
});
export default dryv.app({ name: "edge" }).groups(g);
