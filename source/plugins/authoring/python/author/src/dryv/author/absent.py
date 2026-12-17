"""What a filter does when its value is not sent: `SKIP`, `EMPTY` or `REQUIRE`."""

from typing import Literal

SKIP: Literal["skip"] = "skip"
EMPTY: Literal["empty"] = "empty"
REQUIRE: Literal["require"] = "require"

__all__ = ["EMPTY", "REQUIRE", "SKIP"]
