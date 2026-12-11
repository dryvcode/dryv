from __future__ import annotations

import pytest

from dryv.api.cli.serve import (
    _DEFAULT_ENGINE_FACTORY,
    _DEFAULT_MAX_REQUEST_SIZE_MB,
    _parser,
)
from dryv.api.engine import EnginePort, load_engine


def test_serve_defaults_to_builtin_engine_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "DRYV_API_DEBUG",
        "DRYV_API_MAX_REQUEST_SIZE_MB",
        "DRYV_API_CONCURRENT_GENERATIONS",
        "DRYV_API_GENERATION_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    args = _parser().parse_args(["serve"])

    assert args.engine_factory == _DEFAULT_ENGINE_FACTORY
    assert args.max_request_size_mb == _DEFAULT_MAX_REQUEST_SIZE_MB
    assert args.concurrent_generations == 2
    assert args.generation_timeout_seconds == 300
    assert args.debug is False
    assert args.no_color is False
    assert args.projection_workers is None
    assert isinstance(load_engine(args.engine_factory), EnginePort)


def test_serve_accepts_debug_and_no_color_flags() -> None:
    args = _parser().parse_args(["serve", "--debug", "--no-color"])

    assert args.debug is True
    assert args.no_color is True


def test_serve_can_enable_debug_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRYV_API_DEBUG", "true")

    args = _parser().parse_args(["serve"])

    assert args.debug is True


def test_serve_accepts_request_size_from_flag() -> None:
    args = _parser().parse_args(["serve", "--max-request-size-mb", "12"])

    assert args.max_request_size_mb == 12


def test_serve_accepts_request_size_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DRYV_API_MAX_REQUEST_SIZE_MB", "24")

    args = _parser().parse_args(["serve"])

    assert args.max_request_size_mb == 24


def test_serve_accepts_generation_limit_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRYV_API_CONCURRENT_GENERATIONS", "3")
    monkeypatch.setenv("DRYV_API_GENERATION_TIMEOUT_SECONDS", "240")
    args = _parser().parse_args(["serve"])

    assert args.concurrent_generations == 3
    assert args.generation_timeout_seconds == 240


@pytest.mark.parametrize("flag", ["--insecure-no-auth", "--static-api-key"])
def test_serve_has_no_authentication_options(flag: str) -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["serve", flag, "x" * 32])


def test_serve_accepts_a_projection_worker_count() -> None:
    assert _parser().parse_args(["serve", "--projection-workers", "0"]).projection_workers == 0
    assert _parser().parse_args(["serve", "--projection-workers", "3"]).projection_workers == 3


def test_serve_help_formats_literal_percentages(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as result:
        _parser().parse_args(["serve", "--help"])
    assert result.value.code == 0
    assert "about 4% faster" in capsys.readouterr().out
