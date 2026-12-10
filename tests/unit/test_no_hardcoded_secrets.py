"""Guard against committed credentials.

The repository shipped a live gateway key as a default argument once
(`scripts/cpa_muse_bridge.py`), which is exactly the kind of leak that survives
review because it looks like a harmless fallback. This test scans the tracked
text files for credential-looking literals; placeholders are allowed.
"""

from __future__ import annotations

import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Patterns that are long/high-entropy enough to be real credentials.
SECRET_PATTERNS = (
    re.compile(r"\boc_sk_[A-Za-z0-9]{16,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
    re.compile(r"\bsk-proj-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
)

# Obvious placeholders and documentation examples are fine.
ALLOWED_SUBSTRINGS = (
    "your-",
    "xxx",
    "...",
    "<",
    "example",
    "placeholder",
    "mock",
    "test-key",
    "dummy",
    "redacted",
)

SKIP_SUFFIXES = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".icns",
    ".pdf",
    ".whl",
    ".parquet",
    ".npy",
    ".sqlite3",
    ".db",
    ".lock",
    ".min.js",
)


def _tracked_text_files() -> list[pathlib.Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=str(ROOT),
        capture_output=True,
        check=True,
    )
    paths = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", errors="replace")
        if rel.endswith(SKIP_SUFFIXES):
            continue
        paths.append(ROOT / rel)
    return paths


@pytest.mark.skipif(
    not (ROOT / ".git").exists(), reason="secret scan needs a git checkout"
)
def test_tracked_files_contain_no_live_credentials():
    offenders: list[str] = []
    for path in _tracked_text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            lowered = line.lower()
            if any(token in lowered for token in ALLOWED_SUBSTRINGS):
                continue
            for pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    offenders.append(
                        f"{path.relative_to(ROOT)}:{lineno}: {pattern.pattern}"
                    )
    assert offenders == [], (
        "credential-looking literal(s) found in tracked files:\n  "
        + "\n  ".join(offenders)
    )
