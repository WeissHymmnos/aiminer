"""Golden-sample baseline for the strategy core.

These are hand-derived, fully deterministic cases: every expected number below
can be recomputed on paper from the signals and labels. They exist so that the
Python implementation (and any future Rust/Polars port) has a fixed reference
instead of "whatever the code happens to output today".

Cost conventions (pinned here on purpose, see improvement_plan.md):
* `StrategyBacktester` charges per-side `commission_bps + slippage_bps` against
  **two-way** turnover (`Σ|Δw|`), so a full flip costs `2 * gross * rate`.
* `RiceQuantEval` / `FixedCostImpactModel` charge `cost_bps` against
  **one-way** turnover (`Σ|Δw| / 2`).
"""

from __future__ import annotations

import pandas as pd
import pytest

from aiminer.core.strategy import StrategyBacktester, StrategyConfig

DATES = pd.date_range("2024-01-01", periods=4, freq="D")


def _config(**overrides) -> StrategyConfig:
    base = {
        "strategy_mode": "cross_sectional",
        "signal_source": "expression",
        "direction": "long_short",
        "selection_rule": "top_bottom_n",
        "top_n": 1,
        "bottom_n": 1,
        "rebalance_freq": "daily",
        "max_weight_per_position": 1.0,
        "min_holding_days": 1,
        "commission_bps": 0.0,
        "slippage_bps": 0.0,
    }
    base.update(overrides)
    return StrategyConfig(**base)


def _cross_sectional_panel() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ranking flips on day 3; only A and D carry labels."""
    signal = pd.DataFrame(
        [[3.0, 2.0, 1.0, 0.0], [3.0, 2.0, 1.0, 0.0],
         [0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 2.0, 3.0]],
        index=DATES,
        columns=["A", "B", "C", "D"],
    )
    labels = pd.DataFrame(
        [[0.01, 0.0, 0.0, -0.01], [0.02, 0.0, 0.0, -0.02],
         [-0.01, 0.0, 0.0, 0.01], [0.03, 0.0, 0.0, -0.03]],
        index=DATES,
        columns=["A", "B", "C", "D"],
    )
    return signal, labels


def test_cross_sectional_golden_positions_and_returns():
    signal, labels = _cross_sectional_panel()
    result = StrategyBacktester(_config()).run(signal, labels)

    # Day 1-2: long A (+1), short D (-1); gross 2 -> normalized to +0.5/-0.5.
    # Day 3-4: ranking flips -> long D, short A.
    expected_positions = {
        "2024-01-01": {"A": 0.5, "D": -0.5},
        "2024-01-02": {"A": 0.5, "D": -0.5},
        "2024-01-03": {"A": -0.5, "D": 0.5},
        "2024-01-04": {"A": -0.5, "D": 0.5},
    }
    held = {
        day: {k: round(v, 6) for k, v in row.items() if abs(v) > 1e-12}
        for day, row in result["positions"].items()
    }
    # `positions` keeps the tail window, so compare only the rows it exposes.
    for day, row in held.items():
        assert row == expected_positions[day]

    # Gross = pos · label per day, costs are zero in this config.
    expected_daily = {
        "2024-01-01": 0.5 * 0.01 + (-0.5) * (-0.01),   # 0.010
        "2024-01-02": 0.5 * 0.02 + (-0.5) * (-0.02),   # 0.020
        "2024-01-03": (-0.5) * (-0.01) + 0.5 * 0.01,   # 0.010
        "2024-01-04": (-0.5) * 0.03 + 0.5 * (-0.03),   # -0.030
    }
    for day, expected in expected_daily.items():
        assert result["daily_returns"][day] == pytest.approx(expected)

    metrics = result["metrics"]
    # Two-way turnover: build 1.0, hold 0.0, flip 2.0, hold 0.0 -> mean 0.75.
    assert metrics["turnover"] == pytest.approx(0.75)
    assert metrics["gross_return"] == pytest.approx(0.01)
    assert metrics["net_return"] == pytest.approx(0.01)
    assert metrics["cost_drag"] == pytest.approx(0.0)
    assert metrics["gross_exposure"] == pytest.approx(1.0)
    assert metrics["net_exposure"] == pytest.approx(0.0)
    assert metrics["win_rate"] == pytest.approx(0.75)
    assert metrics["max_drawdown"] == pytest.approx(-0.03)


def test_cross_sectional_golden_cost_accounting():
    """Per-side rates are charged against two-way turnover."""
    signal, labels = _cross_sectional_panel()
    config = _config(commission_bps=5.0, slippage_bps=5.0)
    result = StrategyBacktester(config).run(signal, labels)

    # Turnover series: 1.0, 0.0, 2.0, 0.0 -> total 3.0; rate = 10 bps.
    assert result["metrics"]["cost_drag"] == pytest.approx(
        3.0 * 10.0 / 10000.0
    )
    expected_daily = {
        "2024-01-01": 0.010 - 1.0 * 0.001,   # 0.0090
        "2024-01-02": 0.020 - 0.0,           # 0.0200
        "2024-01-03": 0.010 - 2.0 * 0.001,   # 0.0180? no: 0.010-0.002
        "2024-01-04": -0.030 - 0.0,          # -0.0300
    }
    expected_daily["2024-01-03"] = 0.010 - 2.0 * 0.001
    for day, expected in expected_daily.items():
        assert result["daily_returns"][day] == pytest.approx(expected)


def test_ricequant_cost_rate_is_one_way():
    """Factor evaluation charges cost_bps against one-way turnover.

    Day 1 builds a 1.0-gross book (Σ|Δw| = 1.0) -> one-way 0.5;
    day 2 flips it (Σ|Δw| = 2.0) -> one-way 1.0.
    """
    from aiminer.core.alphaeval.market_impact import FixedCostImpactModel

    weights = pd.DataFrame(
        [[0.5, -0.5], [-0.5, 0.5]],
        index=DATES[:2],
        columns=["A", "B"],
    )
    model = FixedCostImpactModel(cost_bps=10.0)
    drag, _ = model.compute_drag(weights_df=weights)

    assert drag.iloc[0] == pytest.approx(0.5 * 10.0 / 10000.0)
    assert drag.iloc[1] == pytest.approx(1.0 * 10.0 / 10000.0)


def test_cost_conventions_differ_by_a_factor_of_two_for_the_same_book():
    """Pinned known difference for the identical weight path.

    Path: build a 1.0-gross book on day 1, flip it on day 2.
    * StrategyBacktester (two-way, 10 bps): 1.0 + 2.0 = 3.0 -> 0.0030
    * FixedCostImpactModel (one-way, 10 bps): 0.5 + 1.0 = 1.5 -> 0.0015
    Aligning the two is a product decision, so the ratio is pinned here.
    """
    from aiminer.core.alphaeval.market_impact import FixedCostImpactModel

    weights = pd.DataFrame(
        [[0.5, -0.5], [-0.5, 0.5]],
        index=DATES[:2],
        columns=["A", "B"],
    )
    labels = pd.DataFrame(
        [[0.0, 0.0], [0.0, 0.0]], index=DATES[:2], columns=["A", "B"]
    )
    strategy = StrategyBacktester(
        _config(commission_bps=10.0, slippage_bps=0.0)
    ).run(weights, labels)
    strategy_drag = strategy["metrics"]["cost_drag"]

    factor = FixedCostImpactModel(cost_bps=10.0)
    drag, _ = factor.compute_drag(weights_df=weights)
    factor_drag = float(drag.sum())

    assert strategy_drag == pytest.approx(3.0 * 10.0 / 10000.0)   # 0.0030
    assert factor_drag == pytest.approx(1.5 * 10.0 / 10000.0)     # 0.0015
    assert strategy_drag == pytest.approx(2.0 * factor_drag)


def test_time_series_min_holding_days_defers_an_exit():
    signal = pd.DataFrame({"A": [0.9, 0.1, 0.9, 0.9]}, index=DATES)
    base = {
        "strategy_mode": "time_series",
        "signal_source": "expression",
        "direction": "long_flat",
        "selection_rule": "threshold",
        "long_threshold": 0.5,
        "exit_threshold": 0.4,
        "rebalance_freq": "daily",
        "max_weight_per_position": 1.0,
        "commission_bps": 0.0,
        "slippage_bps": 0.0,
    }

    fast = StrategyBacktester(_config(min_holding_days=1, **base))
    positions_fast, _ = fast._apply_rebalance_and_constraints(
        fast._build_time_series_positions(signal)
    )
    assert list(positions_fast["A"]) == [1.0, 0.0, 1.0, 1.0]

    slow = StrategyBacktester(_config(min_holding_days=2, **base))
    positions_slow, _ = slow._apply_rebalance_and_constraints(
        slow._build_time_series_positions(signal)
    )
    # The day-2 exit signal is deferred until the position has been held for
    # at least `min_holding_days` observations.
    assert list(positions_slow["A"]) == [1.0, 1.0, 1.0, 1.0]


def test_time_series_nan_signal_holds_the_existing_position():
    """A missing observation is not a sell signal."""
    signal = pd.DataFrame(
        {"A": [0.9, None, 0.9, 0.9]}, index=DATES, dtype=float
    )
    backtester = StrategyBacktester(
        _config(
            strategy_mode="time_series",
            direction="long_flat",
            selection_rule="threshold",
            long_threshold=0.5,
            exit_threshold=0.4,
            min_holding_days=1,
        )
    )
    positions = backtester._build_time_series_positions(signal)
    assert list(positions["A"]) == [1.0, 1.0, 1.0, 1.0]


def test_max_positions_truncates_and_normalizes_to_the_budget():
    signal = pd.DataFrame(
        [[3.0, 2.0, 1.0], [1.0, 3.0, 2.0]],
        index=DATES[:2],
        columns=["A", "B", "C"],
    )
    config = _config(
        direction="long_only",
        selection_rule="top_n",
        top_n=2,
        bottom_n=None,
        max_positions=1,
    )
    backtester = StrategyBacktester(config)
    desired = backtester._build_cross_sectional_positions(signal)
    positions, _ = backtester._apply_rebalance_and_constraints(desired)

    # top_n=2 would hold A+B at 0.5 each; max_positions=1 keeps the strongest
    # name and re-normalizes it to the full budget.
    assert positions.loc[DATES[0], "A"] == pytest.approx(1.0)
    assert positions.loc[DATES[0], "B"] == pytest.approx(0.0)
    assert positions.loc[DATES[1], "B"] == pytest.approx(1.0)
    assert positions.loc[DATES[1], "A"] == pytest.approx(0.0)
    assert positions.loc[DATES[1], "C"] == pytest.approx(0.0)


def test_cost_basis_switch_aligns_factor_and_strategy_accounting(monkeypatch):
    """AIMINER_COST_BASIS=per_side doubles the factor-side drag on purpose."""
    from aiminer.core.alphaeval.market_impact import FixedCostImpactModel
    from aiminer.core.alphaeval.rq_eval import (
        RiceQuantEval,
        _resolve_cost_basis,
    )

    assert _resolve_cost_basis() == ("round_trip", 1.0)
    assert _resolve_cost_basis("round_trip") == ("round_trip", 1.0)
    assert _resolve_cost_basis("per-side") == ("per_side", 2.0)
    assert _resolve_cost_basis("bogus") == ("round_trip", 1.0)

    monkeypatch.setenv("AIMINER_COST_BASIS", "per_side")
    evaluator = RiceQuantEval(
        factor_expressions=["close"], cost_bps=10.0, skip_auth=True
    )
    assert evaluator.cost_basis == "per_side"
    assert evaluator.cost_multiplier == 2.0
    assert evaluator.impact_model.cost_bps == pytest.approx(20.0)

    # The same flip now costs what the strategy side charges.
    weights = pd.DataFrame(
        [[0.5, -0.5], [-0.5, 0.5]], index=DATES[:2], columns=["A", "B"]
    )
    drag, _ = evaluator.impact_model.compute_drag(weights_df=weights)
    assert float(drag.iloc[1]) == pytest.approx(2.0 * 10.0 / 10000.0)

    reference = FixedCostImpactModel(cost_bps=10.0)
    ref_drag, _ = reference.compute_drag(weights_df=weights)
    assert float(drag.iloc[1]) == pytest.approx(2 * float(ref_drag.iloc[1]))
