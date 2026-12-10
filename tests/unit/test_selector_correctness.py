import pandas as pd
import pytest

from aiminer.selector import (
    _coerce_returns_series,
    cull_alpha_pool,
    dedupe_alpha_pool_by_returns,
    factor_score,
)


def test_deduplication_accepts_series_and_prefers_zero_to_negative_score():
    returns = pd.Series(
        range(12), index=pd.date_range("2024-01-01", periods=12), dtype=float
    )
    factors = [
        {
            "id": "negative",
            "selection_score": -0.1,
            "perf_metric": 0.05,
            "strategy_daily_returns": returns,
        },
        {
            "id": "zero",
            "selection_score": 0.0,
            "perf_metric": 0.05,
            "strategy_daily_returns": returns,
        },
    ]

    result = dedupe_alpha_pool_by_returns(factors)

    assert [factor["id"] for factor in result] == ["zero"]


@pytest.mark.parametrize("value", [None, "invalid", float("nan"), float("inf")])
def test_invalid_metrics_are_excluded_from_alpha_pool(value):
    factor = {"id": "invalid", "perf_metric": value}

    assert factor_score(factor, "perf_metric") == 0.0
    assert cull_alpha_pool([factor]) == []


def test_return_coercion_drops_invalid_values_without_crashing():
    result = _coerce_returns_series(
        {
            "2024-01-01": "0.1",
            "2024-01-02": "invalid",
            "2024-01-03": float("inf"),
        }
    )

    assert result.tolist() == [0.1]
