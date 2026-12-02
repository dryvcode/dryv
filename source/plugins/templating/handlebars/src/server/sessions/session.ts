import type { TemplatePut } from "#root/src/protocol/contracts.js";

export class TemplateServerSession {
  readonly sessionId: string;
  readonly clientId: string;
  readonly #templates = new Map<string, string>();

  constructor(sessionId: string, clientId: string) {
    this.sessionId = sessionId;
    this.clientId = clientId;
  }

  putTemplate(message: TemplatePut): void {
    this.#templates.set(message.templateId, message.content);
  }

  templateContent(templateId: string): string | undefined {
    return this.#templates.get(templateId);
  }

  clear(): void {
    this.#templates.clear();
  }

  get templateCount(): number {
    return this.#templates.size;
  }
}
