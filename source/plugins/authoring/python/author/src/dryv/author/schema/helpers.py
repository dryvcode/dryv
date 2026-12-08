"""Schema-owned configuration, field relations, and projection helpers."""

from dryv.author.contracts.foundation.vocabulary import SchemaRole as Role
from dryv.author.modules.persistence.storage import Relation as Relation
from dryv.author.modules.persistence.storage import SchemaFacets as Facets
from dryv.author.modules.persistence.storage import relation as relation
from dryv.author.modules.schema.fields import project_field as project_field

__all__ = ["Facets", "Relation", "Role", "project_field", "relation"]
