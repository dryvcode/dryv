import { connect, type Socket } from "node:net";

import { LineDecoder } from "./framing.ts";
import type { Transport } from "./transport.ts";

/**
 * Connects to a local socket: a Unix domain socket path on Linux and macOS, or a Windows named
 * pipe path such as `\\.\pipe\dryv-daemon`. Node uses the same API for both.
 */
export class SocketTransport implements Transport {
  private readonly decoder = new LineDecoder();
  private lineHandler: (line: string) => void = () => {};
  private closeHandler: (error?: Error) => void = () => {};
  private closed = false;

  private constructor(private readonly socket: Socket) {
    socket.on("data", (chunk: Buffer) => {
      try {
        for (const line of this.decoder.push(chunk)) this.lineHandler(line);
      } catch (error) {
        socket.destroy(error instanceof Error ? error : new Error(String(error)));
      }
    });
    socket.on("error", (error) => this.finish(error));
    socket.on("close", () => this.finish());
  }

  static connect(path: string): Promise<SocketTransport> {
    return new Promise((resolve, reject) => {
      const socket = connect({ path });
      const onError = (error: Error): void => reject(error);
      socket.once("error", onError);
      socket.once("connect", () => {
        socket.off("error", onError);
        resolve(new SocketTransport(socket));
      });
    });
  }

  private finish(error?: Error): void {
    if (this.closed) return;
    this.closed = true;
    this.closeHandler(error);
  }

  send(line: string): void {
    if (this.closed) throw new Error("transport is closed");
    this.socket.write(line);
  }

  onLine(handler: (line: string) => void): void {
    this.lineHandler = handler;
  }

  onClose(handler: (error?: Error) => void): void {
    this.closeHandler = handler;
  }

  close(): void {
    this.socket.end();
  }
}
