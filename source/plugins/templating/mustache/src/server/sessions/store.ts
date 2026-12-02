import { randomUUID } from "node:crypto";

import { TemplateServerSession } from "./session.ts";

export class SessionNotFoundError extends Error {
  override readonly name = "SessionNotFoundError";
}

export class SessionStore {
  readonly #sessions = new Map<string, TemplateServerSession>();

  create(clientId: string): TemplateServerSession {
    const session = new TemplateServerSession(randomUUID(), clientId);
    this.#sessions.set(session.sessionId, session);
    return session;
  }

  require(sessionId: string): TemplateServerSession {
    const session = this.#sessions.get(sessionId);
    if (session === undefined) {
      throw new SessionNotFoundError(
        `unknown template session ${JSON.stringify(sessionId)}`,
      );
    }
    return session;
  }

  remove(sessionId: string): boolean {
    const session = this.#sessions.get(sessionId);
    if (session === undefined) return false;
    session.clear();
    return this.#sessions.delete(sessionId);
  }

  get size(): number {
    return this.#sessions.size;
  }
}
