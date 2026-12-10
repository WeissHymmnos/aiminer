import sqlite3

import pandas as pd
import pytest

from aiminer.core import manual_runner
from aiminer.core.strategy import (
    StrategyBacktester,
    StrategyConfig,
    _normalize_positions,
    _rebalance_mask,
    persist_strategy_result,
)


def _threshold_backtest(signal, **overrides):
    config = {
        "strategy_mode": "time_series",
        "direction": "long_flat",
        "selection_rule": "threshold",
        "long_threshold": 0.7,
        "exit_threshold": 0.3,
        "max_weight_per_position": 1.0,
        "commission_bps": 0.0,
        "slippage_bps": 0.0,
        **overrides,
    }
    signal = pd.DataFrame(
        {"A": signal}, index=pd.date_range("2024-01-01", periods=len(signal))
    )
    return StrategyBacktester(StrategyConfig(**config)).run(
        signal, signal * 0.0
    )


def test_strategy_charges_initial_trade_and_drawdown_from_initial_cash():
    result = _threshold_backtest([0.8, 0.8], commission_bps=10.0)

    assert result["raw_returns"].tolist() == [-0.001, 0.0]
    assert result["metrics"]["cost_drag"] == pytest.approx(0.001)
    assert result["metrics"]["max_drawdown"] == pytest.approx(-0.001)
    assert result["period_metrics"]["yearly"]["2024"][
        "max_drawdown"
    ] == pytest.approx(-0.001)


@pytest.mark.parametrize("direction", ["long_flat", "long_only"])
def test_long_threshold_strategy_holds_until_exit_threshold(direction):
    result = _threshold_backtest([0.8, 0.5, 0.2], direction=direction)

    assert result["raw_positions"]["A"].tolist() == [1.0, 1.0, 0.0]


def test_missing_time_series_signal_does_not_create_short_position():
    result = _threshold_backtest(
        [float("nan"), 0.8, float("nan"), 0.2],
        direction="long_short",
        short_threshold=0.3,
        max_positions=1,
    )

    assert result["raw_positions"]["A"].tolist() == [0.0, 1.0, 1.0, -1.0]


def test_minimum_holding_period_preserves_position_limit_and_full_days():
    dates = pd.date_range("2024-01-01", periods=4)
    signal = pd.DataFrame(
        {"A": [1.0, 0.0, 0.0, 0.0], "B": [0.0, 1.0, 1.0, 1.0]},
        index=dates,
    )
    config = StrategyConfig(
        strategy_mode="cross_sectional",
        direction="long_only",
        selection_rule="top_n",
        top_n=1,
        max_positions=1,
        min_holding_days=3,
        max_weight_per_position=1.0,
    )

    result = StrategyBacktester(config).run(signal, signal * 0.0)

    assert result["raw_positions"]["A"].tolist() == [1.0, 1.0, 1.0, 0.0]
    assert result["raw_positions"]["B"].tolist() == [0.0, 0.0, 0.0, 1.0]
    assert result["metrics"]["average_holding_period"] == 3.0


def test_reweighting_does_not_restart_minimum_holding_clock():
    dates = pd.date_range("2024-01-01", periods=4)
    desired = pd.DataFrame(
        {"A": [0.5, 0.5, 0.25, 0.0], "B": [0.0, 0.0, 0.75, 0.75]},
        index=dates,
    )
    config = StrategyConfig(
        strategy_mode="cross_sectional",
        direction="long_only",
        selection_rule="top_n",
        top_n=1,
        min_holding_days=2,
        max_weight_per_position=0.5,
    )
    positions, stats = StrategyBacktester(
        config
    )._apply_rebalance_and_constraints(desired)

    assert positions["A"].iloc[-1] == 0.0
    assert stats["holding_lengths"] == [3]


def test_non_rebalance_days_preserve_capped_weights():
    dates = pd.date_range("2024-01-01", periods=3)
    desired = pd.DataFrame({"A": [0.25] * 3, "B": [0.75] * 3}, index=dates)
    config = StrategyConfig(
        strategy_mode="cross_sectional",
        direction="long_only",
        selection_rule="top_n",
        top_n=2,
        rebalance_freq="weekly",
        max_weight_per_position=0.5,
    )

    positions, _ = StrategyBacktester(
        config
    )._apply_rebalance_and_constraints(desired)

    assert positions["A"].tolist() == [0.25, 0.25, 0.25]
    assert positions["B"].tolist() == [0.5, 0.5, 0.5]


class _FakeStrategyEvaluator:
    def __init__(self, expression: str):
        self.expression = expression

    def fetch_data(self):
        dates = pd.date_range("2024-01-01", periods=5, freq="D")
        index = pd.MultiIndex.from_product(
            [dates, ["A"]], names=["datetime", "instrument"]
        )
        self.factor_data = pd.DataFrame(
            {self.expression: [0.2, 0.8, 0.3, 0.9, 0.4]},
            index=index,
        )
        self.label_data = pd.DataFrame(
            {"label": [0.01, 0.02, -0.01, 0.03, 0.00]},
            index=index,
        )

    def compute_factors(self):
        return None


def test_normalize_positions_does_not_reinflate_clipped_single_name():
    row = pd.Series({"A": 1.0, "B": 0.0})

    normalized = _normalize_positions(row, max_weight=0.10)

    assert normalized["A"] == 0.10
    assert normalized.abs().sum() == 0.10


def test_normalize_positions_respects_cap_after_gross_scaling():
    row = pd.Series({"A": 1.0, "B": 1.0, "C": -1.0})

    normalized = _normalize_positions(row, max_weight=0.20)

    assert float(normalized.abs().max()) <= 0.20
    assert round(float(normalized.abs().sum()), 10) == 0.60


def test_rebalance_mask_marks_first_day_of_week_and_month_only():
    index = pd.to_datetime(
        [
            "2024-01-29",
            "2024-01-30",
            "2024-02-01",
            "2024-02-02",
            "2024-02-05",
        ]
    )

    weekly = _rebalance_mask(index, "weekly").tolist()
    monthly = _rebalance_mask(index, "monthly").tolist()

    assert weekly == [True, False, False, False, True]
    assert monthly == [True, False, True, False, False]


def test_strategy_persistence_keeps_run_scoped_rows_for_same_cache_key(
    tmp_path,
):
    db_path = tmp_path / "alpha_miner.db"
    base_payload = {
        "run_type": "strategy_backtest",
        "strategy_config": {
            "strategy_mode": "cross_sectional",
            "signal_source": "expression",
        },
        "expression": "rank(close)",
        "metrics": {"sharpe": 1.0},
        "daily_returns": {"2024-01-01": 0.01},
        "positions": {},
        "trade_stats": {},
        "chart_paths": {},
        "market": "cn_stock",
        "engine": "pandas",
        "ran_at": "2024-01-01T00:00:00",
        "cache_key": "strategy_cache_same",
    }

    persist_strategy_result(
        db_path,
        {
            **base_payload,
            "strategy_id": "strategy_run_a",
            "run_id": "run_a",
            "source_factor_id": "alpha_1",
            "candidate_rank": 1,
        },
    )
    persist_strategy_result(
        db_path,
        {
            **base_payload,
            "strategy_id": "strategy_run_b",
            "run_id": "run_b",
            "source_factor_id": "alpha_1",
            "candidate_rank": 1,
        },
    )

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT strategy_id, run_id, cache_key FROM strategy_backtests ORDER BY run_id"
        ).fetchall()

    assert rows == [
        ("strategy_run_a", "run_a", "strategy_cache_same"),
        ("strategy_run_b", "run_b", "strategy_cache_same"),
    ]


def test_manual_strategy_cache_materializes_run_scoped_strategy_ids(
    monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        manual_runner,
        "validate_expression",
        lambda _expression: (True, "ok"),
    )
    build_calls = []

    def _build_evaluator(factor_expressions, **_kwargs):
        build_calls.append(factor_expressions[0])
        return _FakeStrategyEvaluator(factor_expressions[0])

    monkeypatch.setattr(
        "aiminer.core.evaluator_factory.build_evaluator", _build_evaluator
    )
    config = {
        "label": "cache-test",
        "strategy_mode": "time_series",
        "direction": "long_flat",
        "selection_rule": "threshold",
        "long_threshold": 0.5,
        "exit_threshold": 0.4,
        "start_date": "2024-01-01",
        "end_date": "2024-01-05",
        "engine": "pandas",
    }

    first = manual_runner.run_manual_strategy_backtest(
        "rank(close)",
        config,
        data_backend="local",
        market_profile="cn_stock",
        local_data_path=str(tmp_path),
        run_id="run_a",
        source_factor_id="alpha_1",
        candidate_rank=1,
    )
    second = manual_runner.run_manual_strategy_backtest(
        "rank(close)",
        config,
        data_backend="local",
        market_profile="cn_stock",
        local_data_path=str(tmp_path),
        run_id="run_b",
        source_factor_id="alpha_1",
        candidate_rank=1,
    )

    assert build_calls == ["rank(close)"]
    assert first["cache_key"] == second["cache_key"]
    assert first["strategy_id"] != second["strategy_id"]
    assert second["cache_hit"] is True

    with sqlite3.connect(tmp_path / "results" / "alpha_miner.db") as conn:
        rows = conn.execute(
            "SELECT strategy_id, run_id, cache_key FROM strategy_backtests ORDER BY run_id"
        ).fetchall()

    assert rows == [
        (first["strategy_id"], "run_a", first["cache_key"]),
        (second["strategy_id"], "run_b", second["cache_key"]),
    ]


def test_strategy_cache_key_includes_signal_multiplier():
    config = {
        "strategy_mode": "time_series",
        "direction": "long_flat",
        "selection_rule": "threshold",
        "long_threshold": 0.5,
    }

    normal = manual_runner.strategy_cache_key_for("rank(close)", config)
    inverted = manual_runner.strategy_cache_key_for(
        "rank(close)",
        config,
        signal_multiplier=-1.0,
    )

    assert normal != inverted
