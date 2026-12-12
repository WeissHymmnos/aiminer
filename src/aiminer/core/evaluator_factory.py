from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any

from aiminer.core.interfaces import BacktestBackend
from aiminer.core.market_profiles import get_market_profile


@dataclass(frozen=True)
class EvaluationConfig:
    data_backend: str
    evaluation_engine: str
    market_mode: str
    market_profile: str
    market_profiles: list[str]
    local_data_path: str | None = None
    local_data_layout: str = "auto"
    market_start: str | None = None
    market_end: str | None = None
    # Explicit universe override (e.g. the manual-backtest market selector).
    # None keeps the profile default.
    market: str | None = None
    # Train/valid/test boundaries. ``None`` lets the evaluator pick defaults
    # (see aiminer.core.alphaeval.holdout.resolve_split_dates).
    valid_split_date: str | None = None
    oos_split_date: str | None = None
    cost_bps: float = 5.0
    slippage_model: str = "fixed"
    impact_gamma: float = 0.1
    portfolio_value: float = 1e7


def resolve_data_backend(
    value: str | None, *, evaluation_mode: str | None = None
) -> str:
    backend = (value or evaluation_mode or "ricequant").strip().lower()
    aliases = {
        "rq": "ricequant",
        "local": "local",
        "csv": "local",
        "parquet": "local",
    }
    return aliases.get(backend, backend)


def _float_or(*values: Any, default: float) -> float:
    """First non-None value as float; an explicit 0.0 must survive.

    `float(get("impact_gamma") or ... or 0.1)` turned the documented
    "impact_gamma=0 disables impact" switch into 0.1.
    """
    for value in values:
        if value is None or value == "":
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return default


def evaluation_config_from_mapping(
    source: dict[str, Any] | Any,
) -> EvaluationConfig:
    get = (
        source.get
        if isinstance(source, dict)
        else lambda name, default=None: getattr(source, name, default)
    )
    market_profile = (get("market_profile") or "cn_stock").strip().lower()
    raw_profiles = get("market_profiles") or [market_profile]
    market_profiles = [
        str(item).strip().lower() for item in raw_profiles if str(item).strip()
    ]
    market_profiles = [market_profile] + [
        item for item in market_profiles if item != market_profile
    ]
    raw_cost_bps = get("cost_bps")
    if raw_cost_bps is None:
        raw_cost_bps = os.environ.get("AIMINER_COST_BPS")
    try:
        cost_bps = float(raw_cost_bps) if raw_cost_bps is not None else 5.0
    except (ValueError, TypeError):
        cost_bps = 5.0

    return EvaluationConfig(
        data_backend=resolve_data_backend(
            get("data_backend"), evaluation_mode=get("evaluation_mode")
        ),
        evaluation_engine=(get("evaluation_engine") or "pandas")
        .strip()
        .lower(),
        market_mode=(get("market_mode") or "single").strip().lower(),
        market_profile=market_profile,
        market_profiles=market_profiles,
        local_data_path=get("local_data_path"),
        local_data_layout=(get("local_data_layout") or "auto").strip().lower(),
        market=get("market") or get("benchmark") or None,
        market_start=get("market_start") or get("market_analysis_start_date"),
        market_end=get("market_end") or get("market_analysis_end_date"),
        valid_split_date=get("valid_split_date")
        or os.environ.get("AIMINER_VALID_SPLIT_DATE")
        or None,
        oos_split_date=get("oos_split_date")
        or os.environ.get("AIMINER_OOS_SPLIT_DATE")
        or None,
        cost_bps=cost_bps,
        slippage_model=(
            get("slippage_model")
            or get("market_impact_model")
            or os.environ.get("AIMINER_SLIPPAGE_MODEL")
            or "fixed"
        )
        .strip()
        .lower(),
        impact_gamma=_float_or(
            get("impact_gamma"),
            os.environ.get("AIMINER_IMPACT_GAMMA"),
            default=0.1,
        ),
        portfolio_value=_float_or(
            get("portfolio_value"),
            os.environ.get("AIMINER_PORTFOLIO_VALUE"),
            default=1e7,
        ),
    )


def build_evaluator(
    *,
    factor_expressions: list[str],
    config: EvaluationConfig,
    test_start_date: str | None = None,
    test_end_date: str | None = None,
    daily_normalize: bool = True,
    skip_auth: bool = False,
) -> BacktestBackend:
    profile = get_market_profile(config.market_profile)
    start_date = test_start_date or config.market_start or "2018-01-01"
    end_date = test_end_date or config.market_end or "2025-12-31"

    if config.data_backend == "ricequant":
        if config.market_mode == "mixed":
            raise ValueError(
                "ricequant backend does not support mixed market mode."
            )
        if profile.name != "cn_stock":
            raise ValueError(
                "ricequant backend currently supports cn_stock only."
            )
        from aiminer.core.alphaeval.rq_eval import RiceQuantEval

        return RiceQuantEval(
            factor_expressions=factor_expressions,
            test_start_date=start_date,
            test_end_date=end_date,
            market=config.market or profile.default_market,
            daily_normalize=daily_normalize,
            engine=config.evaluation_engine,
            valid_split_date=config.valid_split_date,
            oos_split_date=config.oos_split_date,
            cost_bps=config.cost_bps,
            slippage_model=config.slippage_model,
            impact_gamma=config.impact_gamma,
            portfolio_value=config.portfolio_value,
            skip_auth=skip_auth,
        )

    if config.data_backend == "qlib":
        if config.market_mode == "mixed":
            raise ValueError(
                "qlib backend does not support mixed market mode yet."
            )
        if profile.name == "futures":
            raise ValueError(
                "qlib backend does not support futures market_profile."
            )
        from aiminer.core.alphaeval.modeltester import AlphaEval

        return AlphaEval(
            factor_expressions=factor_expressions,
            test_start_date=start_date,
            test_end_date=end_date,
            daily_normalize=daily_normalize,
            market_profile=profile.name,
            qlib_market=profile.qlib_market,
            qlib_region=profile.qlib_region,
        )

    if config.data_backend == "local":
        if not config.local_data_path:
            raise ValueError(
                "local backend requires local_data_path to be configured."
            )
        from aiminer.core.alphaeval.local_eval import LocalDataEval

        market_profiles = (
            config.market_profiles
            if config.market_mode in {"batch", "mixed"}
            else [config.market_profile]
        )
        market_name = (
            "LOCAL_MIXED"
            if config.market_mode == "mixed"
            else config.market
            or get_market_profile(market_profiles[0]).default_market
        )
        return LocalDataEval(
            factor_expressions=factor_expressions,
            test_start_date=start_date,
            test_end_date=end_date,
            market=market_name,
            daily_normalize=daily_normalize,
            engine=config.evaluation_engine,
            local_data_path=config.local_data_path,
            local_data_layout=config.local_data_layout,
            market_profile=config.market_profile,
            market_profiles=market_profiles,
            market_mode=config.market_mode,
            valid_split_date=config.valid_split_date,
            oos_split_date=config.oos_split_date,
            cost_bps=config.cost_bps,
            slippage_model=config.slippage_model,
            impact_gamma=config.impact_gamma,
            portfolio_value=config.portfolio_value,
        )

    raise ValueError(f"Unsupported data backend: {config.data_backend}")
