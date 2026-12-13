"""The one error shape of the protocol, and the codes Dryv fixes."""

from __future__ import annotations

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
PROTOCOL_MISMATCH = -32003
FAILURE = 1000
CANCELLED = 1001
NOT_AVAILABLE = 1002
UNAUTHORIZED = 1003
NOT_INITIALIZED = 1004
BUSY = 1005

# A value that is already JSON: what `json.loads` returns and `json.dumps` accepts.
Json = None | bool | int | float | str | list["Json"] | dict[str, "Json"]


class RpcError(Exception):
    """Raised by a handler to answer a request with an error."""

    def __init__(
        self,
        code: int,
        message: str,
        *,
        failure: str | None = None,
        payload: Json = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.failure = failure
        self.payload = payload

    def to_json(self) -> Json:
        error: dict[str, Json] = {"code": self.code, "message": self.message}
        if self.failure is not None:
            data: dict[str, Json] = {"failure": self.failure}
            if self.payload is not None:
                data["payload"] = self.payload
            error["data"] = data
        return error


def declared_failure(code: str, message: str, payload: Json = None) -> RpcError:
    """A Failure the Operation declares: code 1000 with a typed payload."""
    return RpcError(FAILURE, message, failure=code, payload=payload)
