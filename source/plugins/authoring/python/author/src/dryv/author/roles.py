"""Role words per concept: `Field(Title).roles(FieldRole.TITLE)`, `docs.roles(GroupRole.DOMAIN)`."""

from dryv.author.contracts.foundation.roles import CHEAP as CHEAP
from dryv.author.contracts.foundation.roles import COSTLY as COSTLY
from dryv.author.contracts.foundation.roles import ApplicationRole as ApplicationRole
from dryv.author.contracts.foundation.roles import CostRole as CostRole
from dryv.author.contracts.foundation.roles import ExpressionRole as ExpressionRole
from dryv.author.contracts.foundation.roles import FailureRole as FailureRole
from dryv.author.contracts.foundation.roles import FeatureRole as FeatureRole
from dryv.author.contracts.foundation.roles import FieldRole as FieldRole
from dryv.author.contracts.foundation.roles import GroupRole as GroupRole
from dryv.author.contracts.foundation.roles import PropertyRole as PropertyRole
from dryv.author.contracts.foundation.roles import QueryRole as QueryRole

__all__ = [
    "CHEAP",
    "COSTLY",
    "ApplicationRole",
    "CostRole",
    "ExpressionRole",
    "FailureRole",
    "FeatureRole",
    "FieldRole",
    "GroupRole",
    "PropertyRole",
    "QueryRole",
]
