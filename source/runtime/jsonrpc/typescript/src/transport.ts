/** A transport moves lines. It knows nothing about JSON-RPC. */
export interface Transport {
  /** Send one already-encoded line (it ends with a newline). */
  send(line: string): void;
  /** Called once per received line (without the newline). */
  onLine(handler: (line: string) => void): void;
  /** Called once when the connection closes, with an error when it was not a clean close. */
  onClose(handler: (error?: Error) => void): void;
  close(): void | Promise<void>;
}
