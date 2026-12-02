import type { FastifyInstance } from "fastify";
import type { RawData } from "ws";

import type {
  RenderFileRequest,
  TemplateClientMessage,
  TemplateServerMessage,
} from "#root/src/protocol/contracts.js";
import { encodeTemplateServerMessage } from "#root/src/protocol/encoding.js";
import {
  ProtocolError,
  parseTemplateClientMessageText,
} from "#root/src/protocol/parsers.js";
import type { HandlebarsRenderer } from "#root/src/rendering/renderer.js";
import type { TemplateServerSession } from "#root/src/server/sessions/session.js";
import {
  SessionNotFoundError,
  type SessionStore,
} from "#root/src/server/sessions/store.js";

const WS_PROTOCOL_ERROR = 1002;
const WS_UNSUPPORTED_DATA = 1003;

export function registerWebSocketRoute(
  app: FastifyInstance,
  store: SessionStore,
  renderer: HandlebarsRenderer,
): void {
  app.get("/ws", { websocket: true }, (socket) => {
    let attached: TemplateServerSession | undefined;

    socket.on("message", (data, isBinary) => {
      if (isBinary) {
        socket.close(
          WS_UNSUPPORTED_DATA,
          "template protocol messages must be text JSON",
        );
        return;
      }

      try {
        const message = parseTemplateClientMessageText(rawText(data));
        const result = handleMessage(
          socket,
          store,
          renderer,
          attached,
          message,
        );
        attached = result.attached;
        if (result.close) socket.close();
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        socket.close(WS_PROTOCOL_ERROR, message);
      }
    });
  });
}

interface MessageResult {
  readonly attached: TemplateServerSession | undefined;
  readonly close: boolean;
}

interface SendSocket {
  send(data: string): void;
}

function handleMessage(
  socket: SendSocket,
  store: SessionStore,
  renderer: HandlebarsRenderer,
  attached: TemplateServerSession | undefined,
  message: TemplateClientMessage,
): MessageResult {
  if (message.type === "session.attach") {
    if (attached !== undefined)
      throw new ProtocolError("template session is already attached");
    let session: TemplateServerSession;
    try {
      session = store.require(message.sessionId);
    } catch (error) {
      if (error instanceof SessionNotFoundError) {
        throw new ProtocolError("unknown sessionId");
      }
      throw error;
    }
    if (session.clientId !== message.clientId) {
      throw new ProtocolError("clientId does not own this session");
    }
    send(socket, { type: "session.attached", sessionId: session.sessionId });
    return { attached: session, close: false };
  }

  if (attached === undefined) {
    throw new ProtocolError(
      "session.attach must be the first WebSocket message",
    );
  }

  if (message.type === "session.close") {
    requireOwner(attached, message.clientId, message.sessionId);
    store.remove(attached.sessionId);
    send(socket, { type: "session.closed", sessionId: attached.sessionId });
    return { attached: undefined, close: true };
  }

  if (message.type === "template.put") {
    attached.putTemplate(message);
    send(socket, { type: "template.ready", templateId: message.templateId });
    return { attached, close: false };
  }

  renderFile(socket, attached, renderer, message);
  return { attached, close: false };
}

function renderFile(
  socket: SendSocket,
  session: TemplateServerSession,
  renderer: HandlebarsRenderer,
  request: RenderFileRequest,
): void {
  const template = session.templateContent(request.templateId);
  if (template === undefined) {
    send(socket, {
      type: "file.failed",
      fileId: request.fileId,
      message: `unknown templateId ${JSON.stringify(request.templateId)}`,
    });
    return;
  }

  send(socket, { type: "file.started", fileId: request.fileId });
  try {
    const content = renderer.render({
      template,
      context: request.context,
      configuration: request.configuration,
    });
    if (content.length > 0) {
      send(socket, { type: "file.chunk", fileId: request.fileId, content });
    }
    send(socket, { type: "file.completed", fileId: request.fileId });
  } catch (error) {
    const message =
      error instanceof Error
        ? error.message.trim() || error.name
        : String(error);
    send(socket, { type: "file.failed", fileId: request.fileId, message });
  }
}

function requireOwner(
  session: TemplateServerSession,
  clientId: string,
  sessionId: string,
): void {
  if (session.sessionId !== sessionId) {
    throw new ProtocolError("session.close returned a different sessionId");
  }
  if (session.clientId !== clientId) {
    throw new ProtocolError("clientId does not own this session");
  }
}

function send(socket: SendSocket, message: TemplateServerMessage): void {
  socket.send(encodeTemplateServerMessage(message));
}

function rawText(data: RawData): string {
  if (Buffer.isBuffer(data)) return data.toString("utf8");
  if (Array.isArray(data)) return Buffer.concat(data).toString("utf8");
  return Buffer.from(data).toString("utf8");
}
