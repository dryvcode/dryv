from dryv.compiler.modules.lowering import compile_app, compile_ir

from .compatibility import AuthorCompatibilityError, validate_author_compatibility
from .version import (
    AUTHOR_COMPATIBILITY,
    COMPILER_VERSION,
    SUPPORTED_AUTHORING_PROTOCOLS,
    SUPPORTED_RUNTIME_IR_VERSIONS,
    __version__,
)

__all__ = [
    "AUTHOR_COMPATIBILITY",
    "COMPILER_VERSION",
    "SUPPORTED_AUTHORING_PROTOCOLS",
    "SUPPORTED_RUNTIME_IR_VERSIONS",
    "AuthorCompatibilityError",
    "__version__",
    "compile_app",
    "compile_ir",
    "validate_author_compatibility",
]
