"""Compiler execution diagnostics."""


class ProjectPythonError(RuntimeError):
    """Raised when the project Python environment cannot execute authored source."""

    def __init__(self, message: str, *, path: str | None = None, line: int | None = None) -> None:
        super().__init__(message)
        self.path = path
        self.line = line
