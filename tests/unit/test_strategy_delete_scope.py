"""Strategy history deletion must be scoped to a single strategy id."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from aiminer.api import app
from aiminer.core.settings import build_settings
from aiminer.core.strategy import persist_strategy_result


def _payload(strategy_id: str, run_id: str, cache_key: str) -> dict:
    return {
        "strategy_id": strategy_id,
        "label": f"shared-expression-{strategy_id}",
        "run_type": "strategy_backtest",
        "expression": "Rank(Delta($close, 5))",
        "strategy_config": {
            "label": "shared expression",
            "strategy_mode": "time_series",
            "signal_source": "expression",
            "direction": "long_flat",
            "selection_rule": "threshold",
        },
        "metrics": {"sharpe": 1.0},
        "daily_returns": {"2024-01-01": 0.01},
        "positions": {},
        "trade_stats": {},
        "chart_paths": {},
        "market": "cn_stock",
        "engine": "pandas",
        "ran_at": "2024-01-01T00:00:00",
        "run_id": run_id,
        "cache_key": cache_key,
    }


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    db_path = results / "alpha_miner.db"
    settings = build_settings(
        {
            "data_dir": str(tmp_path / "data"),
            "results_dir": str(results),
            "mode": "ricequant",
            "data_backend": "local",
            "local_data_path": str(tmp_path / "data"),
        }
    )
    persist_strategy_result(
        db_path, _payload("strategy_keep_a", "run_a", "cache_same")
    )
    persist_strategy_result(
        db_path, _payload("strategy_drop_b", "run_b", "cache_same")
    )
    # `_db_connect()` lives in common.py and reads common.DB_PATH; the
    # endpoint also checks strategy.DB_PATH directly.
    monkeypatch.setattr("aiminer.routers.common.DB_PATH", db_path)
    monkeypatch.setattr("aiminer.routers.strategy.DB_PATH", db_path)
    monkeypatch.setattr("aiminer.routers.strategy.SETTINGS", settings)
    return db_path, TestClient(app)


def _ids(db_path: Path) -> set[str]:
    import sqlite3

    with sqlite3.connect(str(db_path)) as conn:
        rows = conn.execute(
            "select strategy_id from strategy_backtests"
        ).fetchall()
    return {row[0] for row in rows}


def test_delete_removes_only_the_targeted_strategy(seeded):
    db_path, client = seeded
    assert _ids(db_path) == {"strategy_keep_a", "strategy_drop_b"}

    response = client.delete("/api/strategy/strategy_drop_b")

    assert response.status_code == 200
    # Same expression + same cache key in another run must survive.
    assert _ids(db_path) == {"strategy_keep_a"}


def test_delete_missing_strategy_returns_404(seeded):
    db_path, client = seeded

    response = client.delete("/api/strategy/strategy_missing")

    assert response.status_code == 404
    assert _ids(db_path) == {"strategy_keep_a", "strategy_drop_b"}


def test_delete_rejects_path_traversal_segments(seeded):
    db_path, client = seeded

    response = client.delete("/api/strategy/..%2F..%2Fetc%2Fpasswd")

    # Either the router refuses the malformed path or the id guard rejects it;
    # in both cases nothing may be deleted.
    assert response.status_code in {400, 404, 405}
    assert _ids(db_path) == {"strategy_keep_a", "strategy_drop_b"}


def test_safe_segment_rejects_non_identifier_values():
    from fastapi import HTTPException

    from aiminer.routers.common import _safe_segment

    for raw in ("../etc/passwd", "a/b", "", "has space", "quote'x"):
        with pytest.raises(HTTPException) as excinfo:
            _safe_segment(raw)
        assert excinfo.value.status_code == 400
    assert _safe_segment("strategy_keep_a") == "strategy_keep_a"
