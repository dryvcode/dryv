"""Neutral facet words shared by every transport."""

from dryv.author.modules.interface.facets import Named as Named
from dryv.author.modules.interface.facets import RestOf as RestOf
from dryv.author.modules.interface.facets import named as named
from dryv.author.modules.schema.derivation import drop as drop

__all__ = ["Named", "RestOf", "drop", "named"]
