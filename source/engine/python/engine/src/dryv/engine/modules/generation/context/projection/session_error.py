from __future__ import annotations


class ContextProjectionError(RuntimeError):
    def __init__(self, code: str, message: str, *, path: str | None = None) -> None:
        self.code = code
        self.path = path
        super().__init__(message if path is None else f"{path}: {message}")
