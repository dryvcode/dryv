from __future__ import annotations

import pytest

from dryv.api.plugins.templates.process import _template_server_environment


def test_template_server_environment_does_not_inherit_api_virtualenv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VIRTUAL_ENV", "/tmp/api-venv")
    monkeypatch.setenv("DRYV_TEST_MARKER", "preserved")

    environment = _template_server_environment()

    assert "VIRTUAL_ENV" not in environment
    assert environment["DRYV_TEST_MARKER"] == "preserved"
