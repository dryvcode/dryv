import type { FastifyInstance } from "fastify";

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
  "analysis.unsupported",
  "render.snapshot.unsupported",
  "template.upload",
  "render.file",
  "stream.output",
  "session.state",
]);

export function registerHttpRoutes(
  app: FastifyInstance,
  store: SessionStore,
): void {
  app.get("/", async (request, reply) => {
    const websocketScheme = request.protocol === "https" ? "wss" : "ws";
    const info: ServerInfo = {
      kind: TEMPLATE_SERVER_KIND,
      name: "mustache",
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
