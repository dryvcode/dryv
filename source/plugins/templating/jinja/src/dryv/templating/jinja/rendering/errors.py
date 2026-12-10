"""Turn a failed analysis or render into a message the pack author can act on."""

from __future__ import annotations

from jinja2 import TemplateError, TemplateSyntaxError

# What running a template can raise: Jinja's own errors, and ordinary errors from the expressions in it.
RENDER_ERRORS = (TemplateError, ValueError, TypeError, LookupError, ArithmeticError, AttributeError)


def describe_render_error(exc: Exception) -> str:
    """The error type, its message and, for a syntax error, the template line."""

    message = str(exc).strip()
    if isinstance(exc, TemplateSyntaxError):
        message = f"line {exc.lineno}: {message}"
    name = type(exc).__name__
    return f"{name}: {message}" if message else name
