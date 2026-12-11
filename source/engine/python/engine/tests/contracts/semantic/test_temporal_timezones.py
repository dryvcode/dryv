from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DailySchedule


def test_daily_schedule_preserves_iana_timezone() -> None:
    schedule = DailySchedule(hour=9, minute=30, time_zone="Africa/Nairobi")
    assert schedule.time_zone == "Africa/Nairobi"


def test_daily_schedule_rejects_unknown_timezone() -> None:
    with pytest.raises(ValidationError, match="unknown IANA timezone"):
        DailySchedule(hour=9, time_zone="Mars/Olympus_Mons")
