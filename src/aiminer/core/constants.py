"""
Core constants for the AI Alpha Miner system.

This module centralizes all magic numbers and configuration defaults used across
the system to ensure consistency and ease of maintenance.
"""

# Sentinel value representing a missing or invalid Information Coefficient (IC)
MISSING_IC_SENTINEL: float = -999.0

# Standard number of trading days in a year for annualized metrics calculation
TRADING_DAYS_PER_YEAR: int = 252

# Threshold for accepting a factor in the workflow graph quality gate (graph.py)
# Note: This is semantically distinct from IC_CULL_THRESHOLD, even though they
# share the same numeric value, as they control different stages of the pipeline.
IC_ACCEPT_THRESHOLD: float = 0.005

# Threshold for culling/filtering factors during orthogonalization in the manager (manager.py)
# Note: This is semantically distinct from IC_ACCEPT_THRESHOLD, even though they
# share the same numeric value, as they control different stages of the pipeline.
IC_CULL_THRESHOLD: float = 0.005

# Threshold above which a factor's IC is considered exceptional, triggering early exit
EXCEPTIONAL_IC_THRESHOLD: float = 0.05

DEFAULT_PATIENCE: int = 4

# Default port for the API server
DEFAULT_API_PORT: int = 8000

# Default host address for the API server
DEFAULT_API_HOST: str = "127.0.0.1"

# Default benchmark index code (CSI 300)
DEFAULT_BENCHMARK_INDEX: str = "000300.XSHG"

# Default market name for Qlib evaluation
DEFAULT_QLIB_MARKET: str = "csi300"

# Maximum length of a role label shown in results, logs and the wiki. Longer
# labels are truncated (never replaced: a long role prompt is still a role).
ROLE_LABEL_MAX_CHARS: int = 80


def normalize_role_label(role: str | None) -> str | None:
    """Return a display label for a role prompt.

    Crossover runs label themselves explicitly (`crossover.CROSSOVER_ROLE`), so
    this must never guess from the prompt length: a legitimate role such as
    "专注财报超预期与公告事件驱动的文本挖掘专家" is longer than 20 characters and
    used to be rewritten to "遗传交叉", mis-attributing results.
    """
    if not role:
        return role
    text = str(role).strip()
    if not text:
        return text
    if len(text) <= ROLE_LABEL_MAX_CHARS:
        return text
    return text[: ROLE_LABEL_MAX_CHARS - 1].rstrip() + "…"
