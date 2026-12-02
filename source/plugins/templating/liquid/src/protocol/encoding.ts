import type {
  ServerInfo,
  SessionOpenResponse,
  TemplateServerMessage,
} from "./contracts.ts";

export function encodeServerInfo(info: ServerInfo): string {
  return JSON.stringify(info);
}

export function encodeSessionOpenResponse(
  response: SessionOpenResponse,
): string {
  return JSON.stringify(response);
}

export function encodeTemplateServerMessage(
  message: TemplateServerMessage,
): string {
  return JSON.stringify(message);
}
