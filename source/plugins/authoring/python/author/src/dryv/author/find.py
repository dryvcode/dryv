"""Typed field-query operator values; stored-read predicates have their own vocabulary."""

import sys
import types
from typing import Literal, cast

from dryv.author.contracts.foundation.vocabulary import Filter, FilterSet
from dryv.author.modules.schema.capabilities import find as make_find

ALL = FilterSet.ALL
EQUAL: Literal[Filter.EQUAL] = Filter.EQUAL
NOT_EQUAL: Literal[Filter.NOT_EQUAL] = Filter.NOT_EQUAL
IN: Literal[Filter.IN] = Filter.IN
NOT_IN: Literal[Filter.NOT_IN] = Filter.NOT_IN
CONTAINS: Literal[Filter.CONTAINS] = Filter.CONTAINS
PREFIX: Literal[Filter.PREFIX] = Filter.PREFIX
ENDS_WITH: Literal[Filter.ENDS_WITH] = Filter.ENDS_WITH
GREATER_THAN: Literal[Filter.GREATER_THAN] = Filter.GREATER_THAN
GREATER_THAN_OR_EQUAL: Literal[Filter.GREATER_THAN_OR_EQUAL] = Filter.GREATER_THAN_OR_EQUAL
LESS_THAN: Literal[Filter.LESS_THAN] = Filter.LESS_THAN
LESS_THAN_OR_EQUAL: Literal[Filter.LESS_THAN_OR_EQUAL] = Filter.LESS_THAN_OR_EQUAL
BETWEEN: Literal[Filter.BETWEEN] = Filter.BETWEEN
BEFORE: Literal[Filter.BEFORE] = Filter.BEFORE
AFTER: Literal[Filter.AFTER] = Filter.AFTER
IS_NULL: Literal[Filter.IS_NULL] = Filter.IS_NULL
IS_NOT_NULL: Literal[Filter.IS_NOT_NULL] = Filter.IS_NOT_NULL
EXISTS: Literal[Filter.EXISTS] = Filter.EXISTS
NOT_EXISTS: Literal[Filter.NOT_EXISTS] = Filter.NOT_EXISTS
CONTAINS_ANY: Literal[Filter.CONTAINS_ANY] = Filter.CONTAINS_ANY
CONTAINS_ALL: Literal[Filter.CONTAINS_ALL] = Filter.CONTAINS_ALL
IS_EMPTY: Literal[Filter.IS_EMPTY] = Filter.IS_EMPTY
IS_NOT_EMPTY: Literal[Filter.IS_NOT_EMPTY] = Filter.IS_NOT_EMPTY

__all__ = [
    "AFTER",
    "ALL",
    "BEFORE",
    "BETWEEN",
    "CONTAINS",
    "CONTAINS_ALL",
    "CONTAINS_ANY",
    "ENDS_WITH",
    "EQUAL",
    "EXISTS",
    "GREATER_THAN",
    "GREATER_THAN_OR_EQUAL",
    "IN",
    "IS_EMPTY",
    "IS_NOT_EMPTY",
    "IS_NOT_NULL",
    "IS_NULL",
    "LESS_THAN",
    "LESS_THAN_OR_EQUAL",
    "NOT_EQUAL",
    "NOT_EXISTS",
    "NOT_IN",
    "PREFIX",
]


class _FindModule(types.ModuleType):
    """`find` is the operator namespace and the field rule: `find.EQUAL`, `find(filter=[find.IN])`."""

    __call__ = staticmethod(make_find)
    ALL: FilterSet
    EQUAL: Literal[Filter.EQUAL]
    NOT_EQUAL: Literal[Filter.NOT_EQUAL]
    IN: Literal[Filter.IN]
    NOT_IN: Literal[Filter.NOT_IN]
    CONTAINS: Literal[Filter.CONTAINS]
    PREFIX: Literal[Filter.PREFIX]
    ENDS_WITH: Literal[Filter.ENDS_WITH]
    GREATER_THAN: Literal[Filter.GREATER_THAN]
    GREATER_THAN_OR_EQUAL: Literal[Filter.GREATER_THAN_OR_EQUAL]
    LESS_THAN: Literal[Filter.LESS_THAN]
    LESS_THAN_OR_EQUAL: Literal[Filter.LESS_THAN_OR_EQUAL]
    BETWEEN: Literal[Filter.BETWEEN]
    BEFORE: Literal[Filter.BEFORE]
    AFTER: Literal[Filter.AFTER]
    IS_NULL: Literal[Filter.IS_NULL]
    IS_NOT_NULL: Literal[Filter.IS_NOT_NULL]
    EXISTS: Literal[Filter.EXISTS]
    NOT_EXISTS: Literal[Filter.NOT_EXISTS]
    CONTAINS_ANY: Literal[Filter.CONTAINS_ANY]
    CONTAINS_ALL: Literal[Filter.CONTAINS_ALL]
    IS_EMPTY: Literal[Filter.IS_EMPTY]
    IS_NOT_EMPTY: Literal[Filter.IS_NOT_EMPTY]


sys.modules[__name__].__class__ = _FindModule
find = cast(_FindModule, sys.modules[__name__])
