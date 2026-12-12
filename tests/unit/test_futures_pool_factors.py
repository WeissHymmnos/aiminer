"""Gating test: every strategy factor exists in the live non-simulated pool."""

from __future__ import annotations

from pathlib import Path

import pytest

from aiminer.core.futures_super import (
    assert_factors_in_pool,
    load_pool_factors,
    select_strategy_factors,
)

HAS_LIVE_POOL = (
    Path("results/alpha_miner.db").exists()
    or Path("results/alpha_pool.json").exists()
)
pytestmark = pytest.mark.skipif(
    not HAS_LIVE_POOL, reason="Requires live alpha factor pool on disk"
)


def test_delayed_ic_candidates_are_live_pool_members():
    pool = load_pool_factors()
    # Wide unique net used as the delayed-IC screen universe.
    candidates = select_strategy_factors(
        pool, max_factors=48, max_per_family=48
    )
    assert candidates
    checked = assert_factors_in_pool(candidates)
    assert {f.factor_id for f in checked} == {f.factor_id for f in candidates}
    assert all(f.is_simulated == 0 for f in checked)


def test_selected_factors_exist_in_non_simulated_pool():
    pool = load_pool_factors()
    assert pool, "expected a non-empty live futures pool"
    assert all(f.is_simulated == 0 for f in pool)
    assert all(f.market_profile == "futures" for f in pool)

    selected = select_strategy_factors(pool, max_factors=16)
    assert selected
    checked = assert_factors_in_pool(selected)
    assert [f.factor_id for f in checked] == [f.factor_id for f in selected]

    db = Path("results/alpha_miner.db")
    assert db.exists()
    ids = {f.factor_id for f in pool}
    for factor in selected:
        assert factor.factor_id in ids
        assert factor.is_simulated == 0
        assert factor.expression.strip()


def test_liquidity_screen_is_point_in_time():
    """No survivorship / lookahead: each date sees only trailing liquidity."""
    import pandas as pd

    from aiminer.core.futures_panel import (
        apply_point_in_time_liquidity_screen,
    )

    dates = pd.date_range("2024-01-01", periods=120, freq="D")
    # `early` trades heavily for the first 80 days, then goes dead.
    # `late` is dead for the first 40 days, then trades heavily.
    early_vol = [10000.0] * 80 + [0.0] * 40
    late_vol = [0.0] * 40 + [10000.0] * 80
    panel = pd.concat(
        [
            pd.DataFrame(
                {
                    "datetime": dates,
                    "instrument": "EARLY",
                    "volume": early_vol,
                }
            ),
            pd.DataFrame(
                {
                    "datetime": dates,
                    "instrument": "LATE",
                    "volume": late_vol,
                }
            ),
        ],
        ignore_index=True,
    )

    screened = apply_point_in_time_liquidity_screen(
        panel, min_days=20, min_median_volume=5000.0, window=20
    )

    kept = {
        (row.instrument, row.datetime)
        for row in screened.itertuples(index=False)
    }
    early_start = dates[25]
    late_start = dates[25]
    # On an early date the early contract is tradable, the late one is not.
    assert ("EARLY", early_start) in kept
    assert ("LATE", late_start) not in kept
    # On a late date the reverse holds (no contract is deleted for all time).
    late_only = dates[100]
    assert ("LATE", late_only) in kept
    assert ("EARLY", late_only) not in kept


def test_external_source_gets_its_own_cache_file(tmp_path):
    """Two different `--data-path` roots must not share one cache file."""
    from aiminer.core.futures_panel import _source_cache_path

    repo_cache = tmp_path / "cache"

    first = _source_cache_path(
        tmp_path / "book_a", "cn_futures_contracts_1d.parquet", repo_cache
    )
    second = _source_cache_path(
        tmp_path / "book_b", "cn_futures_contracts_1d.parquet", repo_cache
    )

    assert first != second
    assert first.name.startswith("cn_futures_contracts_1d_")
    assert first.suffix == ".parquet"
