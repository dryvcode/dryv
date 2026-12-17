"""Authoring construction diagnostics."""


class AuthoringError(ValueError):
    """An authored declaration is malformed before canonical compilation.

    `code` is a stable dotted name such as `ir.http.inherited_field_unknown` for the errors that
    have one, else None. It is separate from the message, which stays readable.
    """

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code
