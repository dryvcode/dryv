from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import Dependency


def test_removed_part_containment_reason_is_not_public_inspection_vocabulary() -> None:
    with pytest.raises(ValidationError):
        Dependency(
            source="#/views/Orders/parts/a",
            target="#/views/Orders/parts/b",
            reason="containment",  # type: ignore[arg-type]
        )
