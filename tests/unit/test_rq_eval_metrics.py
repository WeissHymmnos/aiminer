import pandas as pd
import pytest

from aiminer.core.alphaeval.rq_eval import RiceQuantEval


def test_pnl_charges_opening_trade_and_counts_initial_drawdown():
    evaluator = RiceQuantEval(
        factor_expressions=["$close"],
        test_start_date="2024-01-01",
        test_end_date="2024-01-03",
        cost_bps=10.0,
        skip_auth=True,
    )
    dates = pd.date_range("2024-01-01", periods=2)
    index = pd.MultiIndex.from_product(
        [dates, ["A"]], names=["datetime", "instrument"]
    )
    data = pd.DataFrame(
        {"factor": [1.0, 1.0], "label": [-0.1, 0.0]}, index=index
    )

    net = evaluator.calculate_pnl(data)

    assert evaluator.turnover_series.iloc[0] == pytest.approx(0.5)
    assert evaluator.total_cost_drag == pytest.approx(0.0005)
    assert evaluator.effective_cost_bps == pytest.approx(10.0)
    assert evaluator.gross_max_dd == pytest.approx(-0.1)
    assert evaluator.max_dd == pytest.approx(net.iloc[0])


def test_daily_rank_ic_uses_cross_sectional_spearman_rank():
    index = pd.MultiIndex.from_product(
        [pd.to_datetime(["2024-01-01", "2024-01-02"]), ["a", "b", "c"]],
        names=["datetime", "instrument"],
    )
    all_data = pd.DataFrame(
        {
            "factor": [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
            "label": [10.0, 20.0, 30.0, 30.0, 20.0, 10.0],
        },
        index=index,
    )

    rank_ic = RiceQuantEval._daily_rank_ic(all_data)

    assert rank_ic.loc[pd.Timestamp("2024-01-01")] == 1.0
    assert rank_ic.loc[pd.Timestamp("2024-01-02")] == -1.0


def test_pandas_factor_engine_broadcasts_scalar_math_operands():
    dates = pd.date_range("2020-01-01", periods=25)
    instruments = ["a", "b", "c"]
    index = pd.MultiIndex.from_product(
        [dates, instruments], names=["datetime", "instrument"]
    )
    rows = len(index)
    raw_data = pd.DataFrame(
        {
            "close": [10.0 + (i % 25) + (i % 3) for i in range(rows)],
            "volume": [100.0 + (i % 25) * 3 + (i % 3) for i in range(rows)],
        },
        index=index,
    )
    expr = (
        "Mul(Sub(Mul(2, Rank(Div(Cov(Delta(Log($close),1), "
        "Delta(Log($volume),1), 20), Pow(Std(Delta(Log($close),1), 20), 2)))), 1), "
        "Sign(Sub(Mul(Std(Delta(Log($close),1), 20), Sqrt(Div(20,19))), "
        "Ref(Mul(Std(Delta(Log($close),1), 20), Sqrt(Div(20,19))), 5))))"
    )
    evaluator = RiceQuantEval.__new__(RiceQuantEval)
    evaluator.engine = "pandas"
    evaluator.raw_data = raw_data
    evaluator.factor_expressions = [expr]
    evaluator.weights = [1.0]
    evaluator.daily_normalize = True

    evaluator.compute_factors()

    assert expr in evaluator.factor_data.columns
    assert len(evaluator.factor_data) == rows


def test_unknown_field_fails_loudly_instead_of_aliasing_close():
    """`$pe_ratio` used to silently evaluate as `$close`."""
    evaluator = RiceQuantEval(
        factor_expressions=["Sub($pe_ratio, $close)"],
        test_start_date="2024-01-01",
        test_end_date="2024-01-03",
        skip_auth=True,
    )
    dates = pd.date_range("2024-01-01", periods=2)
    index = pd.MultiIndex.from_product(
        [dates, ["A", "B"]], names=["datetime", "instrument"]
    )
    evaluator.raw_data = pd.DataFrame(
        {
            "close": [1.0, 2.0, 3.0, 4.0],
            "open": [1.0, 2.0, 3.0, 4.0],
            "high": [1.0, 2.0, 3.0, 4.0],
            "low": [1.0, 2.0, 3.0, 4.0],
            "volume": [10.0, 20.0, 30.0, 40.0],
            "total_turnover": [10.0, 40.0, 90.0, 160.0],
        },
        index=index,
    )

    with pytest.raises(RuntimeError) as excinfo:
        evaluator.compute_factors()

    assert "pe_ratio" in str(excinfo.value)
    assert "available fields" in str(excinfo.value)
