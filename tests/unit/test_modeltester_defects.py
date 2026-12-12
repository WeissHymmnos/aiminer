"""Regression tests for latent defects in the legacy AlphaEval model tester."""

import math

import numpy as np
import pandas as pd

from aiminer.core.alphaeval.modeltester import AlphaEval


def _bare_eval(n_factors: int) -> AlphaEval:
    """Build AlphaEval without importing qlib in __init__."""
    evaluator = AlphaEval.__new__(AlphaEval)
    evaluator.factor_expressions = [f"factor_{i}" for i in range(n_factors)]
    evaluator.daily_normalize = True
    return evaluator


def test_diversity_is_finite_for_a_single_factor():
    # log(1) == 0 used to divide by zero and report `inf`.
    evaluator = _bare_eval(1)
    rng = np.random.default_rng(3)
    evaluator.factor_data = pd.DataFrame(
        rng.normal(size=(40, 2)),
        index=pd.MultiIndex.from_product(
            [pd.date_range("2024-01-01", periods=20), ["A", "B"]],
            names=["datetime", "instrument"],
        ),
        columns=["f0", "f1"],
    )
    evaluator.factor_expressions = ["only_factor"]

    evaluator.calculate_covariance_entropy()

    assert math.isfinite(float(evaluator.diversity))


def test_first_day_turnover_nan_does_not_poison_pnl():
    # `if turnover` is True for NaN, so the opening day was charged NaN cost.
    evaluator = _bare_eval(2)
    dates = pd.date_range("2024-01-01", periods=3)
    index = pd.MultiIndex.from_product(
        [dates, ["A", "B", "C"]], names=["datetime", "instrument"]
    )
    evaluator.factor_data = pd.DataFrame(
        {
            "factor": [1.0, 2.0, 3.0] * 3,
            "label": [0.01, 0.02, -0.03] * 3,
        },
        index=index,
    )
    evaluator.alphacombo = pd.DataFrame(
        {"combo": [1.0, 2.0, 3.0] * 3}, index=index
    )
    evaluator.label_data = pd.DataFrame(
        {"label": [0.01, 0.02, -0.03] * 3}, index=index
    )

    evaluator.calculate_pnl()

    first_day = evaluator.pnl.iloc[0]
    assert math.isnan(float(first_day["turnover"]))
    assert not math.isnan(float(first_day["pnl"]))
