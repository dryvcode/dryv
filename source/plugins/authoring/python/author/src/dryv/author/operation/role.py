"""Canonical operation roles."""

from dryv.author.contracts.foundation.vocabulary import OperationRole as OperationRole

CREATE = OperationRole.CREATE
UPDATE = OperationRole.UPDATE
DELETE = OperationRole.DELETE
DETAIL = OperationRole.DETAIL
LIST = OperationRole.LIST
SEARCH = OperationRole.SEARCH
VALIDATE = OperationRole.VALIDATE
TRANSFORM = OperationRole.TRANSFORM
ACTION = OperationRole.ACTION

__all__ = [
    "ACTION",
    "CREATE",
    "DELETE",
    "DETAIL",
    "LIST",
    "SEARCH",
    "TRANSFORM",
    "UPDATE",
    "VALIDATE",
    "OperationRole",
]
