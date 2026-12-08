"""Field query-selection vocabulary; distinct from optional field presence."""

from typing import Literal

from dryv.author.contracts.foundation.vocabulary import Selection

DEFAULT: Literal[Selection.DEFAULT] = Selection.DEFAULT
OPTIONAL: Literal[Selection.OPTIONAL] = Selection.OPTIONAL
NEVER: Literal[Selection.NEVER] = Selection.NEVER

__all__ = ["DEFAULT", "NEVER", "OPTIONAL"]
