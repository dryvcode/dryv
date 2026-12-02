import type { FastifyInstance } from "fastify";
import { parseSnapshot, identity } from "#root/src/protocol/analysis.js";
import { parseJsonObject } from "#root/src/protocol/parsers.js";
import { analyze, renderSnapshot } from "#root/src/rendering/analysis.js";

import {
  TEMPLATE_PROTOCOL_VERSION,
  TEMPLATE_SERVER_KIND,
  type ServerInfo,
  type SessionOpenResponse,
} from "#root/src/protocol/contracts.js";
import {
  encodeServerInfo,
  encodeSessionOpenResponse,
} from "#root/src/protocol/encoding.js";
import {
  ProtocolError,
  parseSessionOpenRequest,
} from "#root/src/protocol/parsers.js";
import type { SessionStore } from "#root/src/server/sessions/store.js";

const CAPABILITIES = Object.freeze([
  "analysis.v1alpha1",
  "render.snapshot.strict",
  "render.hermetic",
  "template.upload",
  "render.file",
  "stream.output",
  "session.state",
]);

export function registerHttpRoutes(
  app: FastifyInstance,
  store: SessionStore,
): void {
  app.post("/analysis", async (request, reply) => {
    try {
      const body = parseJsonObject(request.body, "analysis request");
      if (Object.keys(body).join(",") !== "snapshot")
        throw new TypeError("invalid analysis request");
      return analyze(parseSnapshot(body.snapshot, "handlebars"));
    } catch (error) {
      return reply.code(400).send({
        message: error instanceof Error ? error.message : String(error),
      });
    }
  });
  app.post("/render", async (request, reply) => {
    try {
      const body = parseJsonObject(request.body, "render request");
      if (
        Object.keys(body).sort().join(",") !==
        "context,identity,request_id,snapshot"
      )
        throw new TypeError("invalid render request");
      const snapshot = parseSnapshot(body.snapshot, "handlebars");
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
    } catch (error) {
      return reply.code(400).send({
        message: error instanceof Error ? error.message : String(error),
      });
    }
  });
  app.get("/", async (request, reply) => {
    const websocketScheme = request.protocol === "https" ? "wss" : "ws";
    const info: ServerInfo = {
      kind: TEMPLATE_SERVER_KIND,
      name: "handlebars",
      version: "0.0.0",
      protocolVersion: TEMPLATE_PROTOCOL_VERSION,
      ready: true,
      websocketUrl: `${websocketScheme}://${request.host}/ws`,
      sessionUrl: `${request.protocol}://${request.host}/sessions`,
      capabilities: CAPABILITIES,
    };
    return reply
      .type("application/json; charset=utf-8")
      .send(encodeServerInfo(info));
  });

  app.post("/sessions", async (request, reply) => {
    try {
      const opened = parseSessionOpenRequest(request.body);
      const session = store.create(opened.clientId);
      const response: SessionOpenResponse = { sessionId: session.sessionId };
      return reply
        .code(201)
        .type("application/json; charset=utf-8")
        .send(encodeSessionOpenResponse(response));
    } catch (error) {
      if (error instanceof ProtocolError) {
        return reply
          .code(400)
          .type("text/plain; charset=utf-8")
          .send(error.message);
      }
      throw error;
    }
  });
}
