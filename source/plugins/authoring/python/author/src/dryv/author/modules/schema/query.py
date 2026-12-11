"""Static field-query domains over one closed canonical operator enum."""

from typing import Literal, TypeAlias

from dryv.author.contracts.foundation.vocabulary import Filter

UsageFilter: TypeAlias = Literal[
    Filter.IS_NULL, Filter.IS_NOT_NULL, Filter.EXISTS, Filter.NOT_EXISTS
]
ValueFilter: TypeAlias = (
    UsageFilter | Literal[Filter.EQUAL, Filter.NOT_EQUAL, Filter.IN, Filter.NOT_IN]
)
NumberFilter: TypeAlias = (
    ValueFilter
    | Literal[
        Filter.GREATER_THAN,
        Filter.GREATER_THAN_OR_EQUAL,
        Filter.LESS_THAN,
        Filter.LESS_THAN_OR_EQUAL,
        Filter.BETWEEN,
    ]
)
EnumFilter: TypeAlias = ValueFilter | Literal[Filter.BEFORE, Filter.AFTER, Filter.BETWEEN]
# Both ordinary text and temporal properties have Python string values. The compiler checks
# their distinct canonical domains; Python typing must not invent nominal property identities.
TextFilter: TypeAlias = (
    ValueFilter
    | Literal[
        Filter.CONTAINS,
        Filter.PREFIX,
        Filter.ENDS_WITH,
        Filter.BEFORE,
        Filter.AFTER,
        Filter.BETWEEN,
    ]
)
ArrayFilter: TypeAlias = (
    UsageFilter
    | Literal[
        Filter.CONTAINS,
        Filter.CONTAINS_ANY,
        Filter.CONTAINS_ALL,
        Filter.IS_EMPTY,
        Filter.IS_NOT_EMPTY,
    ]
)
