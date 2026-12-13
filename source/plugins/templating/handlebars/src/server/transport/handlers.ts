import { identity, parseSnapshot } from "#root/src/protocol/analysis.js";
import { parseJsonObject } from "#root/src/protocol/parsers.js";
import { analyze, renderSnapshot } from "#root/src/rendering/analysis.js";

const RENDERER = "handlebars";

export const CAPABILITIES = Object.freeze([
  "analysis.v1alpha1",
  "render.snapshot.strict",
  "render.hermetic",
]);

/** The analysis of a snapshot, from an analysis request body. */
export function analysisAnswer(raw: unknown): unknown {
  const body = parseJsonObject(raw, "analysis request");
  if (Object.keys(body).join(",") !== "snapshot")
    throw new TypeError("invalid analysis request");
  return analyze(parseSnapshot(body.snapshot, RENDERER));
}

/** The rendered output of a snapshot, from a render request body. */
export function renderAnswer(raw: unknown): unknown {
  const body = parseJsonObject(raw, "render request");
  if (
    Object.keys(body).sort().join(",") !==
    "context,identity,request_id,snapshot"
  )
    throw new TypeError("invalid render request");
  const snapshot = parseSnapshot(body.snapshot, RENDERER);
  const expected = identity(snapshot);
  const supplied = parseJsonObject(body.identity, "analysis identity");
  if (supplied.digest !== expected.digest)
    throw new TypeError("snapshot identity mismatch; re-analyze");
  if (typeof body.request_id !== "string")
    throw new TypeError("request_id must be a string");
  const content = renderSnapshot(
    snapshot,
    parseJsonObject(body.context, "render context"),
  );
  return { request_id: body.request_id, identity: expected, content };
}
