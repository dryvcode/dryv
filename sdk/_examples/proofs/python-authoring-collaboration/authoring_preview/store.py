"""Review-only domain imports; configuration namespaces contain no app state."""

from .stores import Store as Store
from .stores import Stores as Stores

__all__ = ["Store", "Stores"]
