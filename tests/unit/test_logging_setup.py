"""AIMINER_LOG_LEVEL must actually control log visibility."""

from __future__ import annotations

from loguru import logger
import pytest

from aiminer.core.logging_setup import (
    VALID_LOG_LEVELS,
    configure_logging,
    resolve_log_level,
)


def test_default_level_is_info(monkeypatch):
    monkeypatch.delenv("AIMINER_LOG_LEVEL", raising=False)
    assert resolve_log_level() == "INFO"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("debug", "DEBUG"), (" Warning ", "WARNING"), ("TRACE", "TRACE")],
)
def test_env_level_is_honoured(monkeypatch, value, expected):
    monkeypatch.setenv("AIMINER_LOG_LEVEL", value)
    assert resolve_log_level() == expected


def test_invalid_level_warns_and_falls_back(monkeypatch):
    monkeypatch.setenv("AIMINER_LOG_LEVEL", "shouty")
    assert resolve_log_level("ERROR") == "ERROR"
    assert "shouty" not in VALID_LOG_LEVELS


def test_configure_logging_is_idempotent(tmp_path):
    class _Settings:
        logs_path = tmp_path / "logs"

    configure_logging._configured = set()  # type: ignore[attr-defined]
    before = len(logger._core.handlers)  # type: ignore[attr-defined]
    configure_logging(_Settings())  # type: ignore[arg-type]
    after_first = len(logger._core.handlers)  # type: ignore[attr-defined]
    configure_logging(_Settings())  # type: ignore[arg-type]
    after_second = len(logger._core.handlers)  # type: ignore[attr-defined]

    assert after_first == before + 1
    assert after_second == after_first
    assert list((tmp_path / "logs").glob("aiminer_*.log"))


def test_debug_degrades_are_written_to_the_log_file(tmp_path):
    """The degradation logs added this round must be retrievable on demand."""

    class _Settings:
        logs_path = tmp_path / "logs"

    configure_logging._configured = set()  # type: ignore[attr-defined]
    configure_logging(_Settings(), level="DEBUG")  # type: ignore[arg-type]
    logger.debug("silent-degradation-probe")
    logger.complete()  # flush enqueue=True file sinks

    files = list((tmp_path / "logs").glob("aiminer_*.log"))
    assert files, "configure_logging must create a log file"
    assert any(
        "silent-degradation-probe" in path.read_text(encoding="utf-8")
        for path in files
    )


def test_manager_cli_configures_logging(monkeypatch, tmp_path):
    import aiminer.manager as manager

    calls = {}

    def _fake(settings, **kwargs):
        calls["settings"] = settings
        calls["kwargs"] = kwargs
        return "INFO"

    monkeypatch.setattr(manager, "configure_logging", _fake)
    monkeypatch.chdir(tmp_path)
    # --help exits before any swarm work, so this stays hermetic.
    with pytest.raises(SystemExit):
        manager.main(["--help"])
    assert "settings" in calls


def test_stderr_sink_is_not_duplicated_when_level_changes():
    import aiminer.core.logging_setup as logging_setup

    logging_setup._STDERR_SINK.update(id=None, level=None)
    before = len(logger._core.handlers)  # type: ignore[attr-defined]

    configure_logging(stderr=True, level="DEBUG")
    after_first = len(logger._core.handlers)  # type: ignore[attr-defined]
    configure_logging(stderr=True, level="INFO")
    after_second = len(logger._core.handlers)  # type: ignore[attr-defined]

    assert after_first == before + 1
    assert after_second == after_first
    assert logging_setup._STDERR_SINK["level"] == "INFO"

    logger.remove(logging_setup._STDERR_SINK["id"])
    logging_setup._STDERR_SINK.update(id=None, level=None)
