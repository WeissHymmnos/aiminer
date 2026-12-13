"""Central logging configuration.

Every entry point (CLI, swarm manager, API worker) funnels through here so
that degradation warnings are reachable without patching code: set
``AIMINER_LOG_LEVEL=DEBUG`` to surface ``logger.debug`` fallbacks (for
example the silently-swallowed probe failures), or ``AIMINER_LOG_LEVEL=WARNING``
for quiet runs.

Loguru keeps its own default stderr sink; this module never removes it so
library users are unaffected.
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Any

from loguru import logger

VALID_LOG_LEVELS = (
    "TRACE",
    "DEBUG",
    "INFO",
    "SUCCESS",
    "WARNING",
    "ERROR",
    "CRITICAL",
)
DEFAULT_CONSOLE_LEVEL = "INFO"
DEFAULT_FILE_LEVEL = "DEBUG"

# One stderr sink at a time: the level may be updated, but a second sink would
# print every line twice.
_STDERR_SINK: dict[str, Any] = {"id": None, "level": None}
_CONFIG_LOCK = threading.Lock()
LOG_FILE_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{line} - {message}"


def resolve_log_level(
    default: str = DEFAULT_CONSOLE_LEVEL, env_var: str = "AIMINER_LOG_LEVEL"
) -> str:
    """Return a validated log level from the environment."""
    raw = (os.getenv(env_var) or "").strip().upper()
    if not raw:
        return default
    if raw not in VALID_LOG_LEVELS:
        logger.warning(
            f"Ignoring {env_var}={raw!r}; expected one of "
            f"{', '.join(VALID_LOG_LEVELS)}. Using {default}."
        )
        return default
    return raw


def configure_logging(
    settings: Any | None = None,
    *,
    level: str | None = None,
    file_level: str | None = DEFAULT_FILE_LEVEL,
    stderr: bool = False,
) -> str:
    """Attach file/stderr sinks and return the effective console level.

    Idempotent: repeated calls reuse the file sink and keep exactly one
    stderr sink (its level is replaced in place), so a long-lived process
    (API, TUI) never duplicates log lines.
    """
    console_level = (level or resolve_log_level()).upper()
    already = getattr(configure_logging, "_configured", None)
    if already is None:
        already = set()
        configure_logging._configured = already  # type: ignore[attr-defined]

    logs_path = getattr(settings, "logs_path", None) if settings is not None else None
    with _CONFIG_LOCK:
        if logs_path is not None and file_level:
            try:
                logs_path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                logger.debug(
                    f"configure_logging: cannot create {logs_path}: {exc}"
                )
            else:
                pattern = str(logs_path / "aiminer_{time:YYYY-MM-DD}.log")
                key = (pattern, file_level.upper())
                if key not in already:
                    logger.add(
                        pattern,
                        rotation="10 MB",
                        retention="10 days",
                        level=file_level.upper(),
                        format=LOG_FILE_FORMAT,
                        encoding="utf-8",
                    )
                    already.add(key)

        if stderr:
            if _STDERR_SINK["level"] != console_level:
                previous = _STDERR_SINK["id"]
                if previous is not None:
                    try:
                        logger.remove(previous)
                    except ValueError:
                        pass
                _STDERR_SINK["id"] = logger.add(
                    sys.stderr,
                    level=console_level,
                    format=LOG_FILE_FORMAT,
                )
                _STDERR_SINK["level"] = console_level
    return console_level
