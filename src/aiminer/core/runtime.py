from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import uuid


def utc_now() -> datetime:
    """Return naive UTC datetime without using deprecated datetime.utcnow()."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utc_iso(timespec: str = "seconds") -> str:
    """Return ISO-8601 UTC timestamp string."""
    return utc_now().isoformat(timespec=timespec)


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex[:12]}"


def new_agent_id(index: int) -> str:
    return f"agent_{index:02d}"


def log_context(**kwargs: Any) -> dict[str, Any]:
    return {key: value for key, value in kwargs.items() if value is not None}
