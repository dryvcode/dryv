import websocketPlugin from "@fastify/websocket";
import Fastify, { type FastifyInstance } from "fastify";

import { HandlebarsRenderer } from "#root/src/rendering/renderer.js";
import { SessionStore } from "./sessions/store.ts";
import { registerHttpRoutes } from "./transport/http.ts";
import { registerWebSocketRoute } from "./transport/websocket.ts";

export interface CreateAppOptions {
  readonly logger?: boolean;
  readonly store?: SessionStore;
  readonly renderer?: HandlebarsRenderer;
}

export async function createApp(
  options: CreateAppOptions = {},
): Promise<FastifyInstance> {
  const app = Fastify({
    forceCloseConnections: true,
    logger: options.logger ?? false,
  });
  const store = options.store ?? new SessionStore();
  const renderer = options.renderer ?? new HandlebarsRenderer();

  await app.register(websocketPlugin, {
    preClose(done) {
      for (const socket of this.websocketServer.clients) socket.terminate();
      this.websocketServer.close();
      done();
    },
  });
  registerHttpRoutes(app, store);
  registerWebSocketRoute(app, store, renderer);

  return app;
}
