"""Review-only domain imports; configuration namespaces contain no app state."""

from .foundation import Composite as Composite
from .foundation import Property as Property

__all__ = ["Composite", "Property"]
