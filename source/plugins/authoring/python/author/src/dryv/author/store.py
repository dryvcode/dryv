"""Public domain imports; configuration namespaces contain no app state."""

from dryv.author.modules.persistence.stores import Store as Store
from dryv.author.modules.persistence.stores import Stores as Stores

__all__ = ["Store", "Stores"]
