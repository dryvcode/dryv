/** Codes the runtime itself uses. Remote failures keep the code the server sent. */
export const RpcErrorCode = {
  ParseError: -32700,
  InvalidRequest: -32600,
  MethodNotFound: -32601,
  InvalidParams: -32602,
  InternalError: -32603,
  /** A declared Dryv Failure. `data.failure` carries the Failure code. */
  Failure: 1000,
  /** The request was cancelled. */
  Cancelled: 1001,
  /** Not available (for example the reserved `agent.` namespace). */
  NotAvailable: 1002,
  /** The handshake token is missing or wrong. */
  Unauthorized: 1003,
  /** A request arrived before `initialize` completed. */
  NotInitialized: 1004,
  /** Local only: the connection closed before a response arrived. */
  ConnectionClosed: -32001,
  /** Local only: the call timed out. */
  Timeout: -32002,
  /** Local only: the server speaks another protocol version. */
  ProtocolMismatch: -32003,
} as const;

/** The JSON-RPC error object as it travels on the wire. */
export interface RpcErrorObject {
  code: number;
  message: string;
  data?: RpcErrorData;
}

/** The shared error data shape. A declared Failure sets `failure` (its code) and `payload`. */
export interface RpcErrorData {
  failure?: string;
  payload?: unknown;
}

/** Every error a call can reject with, remote or local. */
export class RpcError extends Error {
  readonly code: number;
  readonly data: RpcErrorData | undefined;

  constructor(code: number, message: string, data?: RpcErrorData) {
    super(message);
    this.name = "RpcError";
    this.code = code;
    this.data = data;
  }

  /** The Dryv Failure code when the server reported a declared failure. */
  get failure(): string | undefined {
    return this.data?.failure;
  }

  /** The Failure payload, when it declared one. */
  get payload(): unknown {
    return this.data?.payload;
  }

  /** True when this is the given declared Failure. */
  is(failure: string): boolean {
    return this.data?.failure === failure;
  }

  static fromObject(error: RpcErrorObject): RpcError {
    return new RpcError(error.code, error.message, error.data);
  }

  toObject(): RpcErrorObject {
    return this.data === undefined
      ? { code: this.code, message: this.message }
      : { code: this.code, message: this.message, data: this.data };
  }
}
