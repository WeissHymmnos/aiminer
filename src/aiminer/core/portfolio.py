from typing import Any, Dict, List

import cvxpy as cp
import numpy as np
import pandas as pd


def calculate_equal_weights(returns_df: pd.DataFrame) -> pd.Series:
    n = returns_df.shape[1]
    if n <= 0:
        return pd.Series(dtype=float)
    weights = np.ones(n) / n
    return pd.Series(weights, index=returns_df.columns)


def calculate_inverse_volatility_weights(returns_df: pd.DataFrame) -> pd.Series:
    """Inverse-volatility weights, robust to flat (zero-variance) columns.

    A column with `std() == 0` (a factor that never trades, or a constant
    series after alignment) used to produce `inf`, then `inf/inf = NaN` for
    *every* weight, which was then persisted as invalid JSON.
    """
    vols = returns_df.std().replace([np.inf, -np.inf], np.nan)
    if vols.empty:
        return calculate_equal_weights(returns_df)
    usable = vols.where(vols > 0)
    if usable.notna().sum() == 0:
        return calculate_equal_weights(returns_df)
    inv_vols = 1.0 / usable
    total = float(inv_vols.sum(min_count=1))
    if not np.isfinite(total) or total <= 0:
        return calculate_equal_weights(returns_df)
    weights = (inv_vols / total).fillna(0.0)
    if not np.isfinite(weights.to_numpy(dtype=float)).all():
        return calculate_equal_weights(returns_df)
    return weights


def calculate_risk_parity_weights(returns_df: pd.DataFrame) -> pd.Series:
    n = returns_df.shape[1]
    cov = returns_df.cov().values

    x = cp.Variable(n)
    # The risk parity problem can be formulated as:
    # minimize (1/2) * x.T * cov * x - sum(log(x))
    objective = cp.Minimize(0.5 * cp.quad_form(x, cov) - sum(cp.log(x)))
    constraints = [x >= 1e-8]

    prob = cp.Problem(objective, constraints)
    prob.solve(solver=cp.SCS)

    if x.value is None:
        raise ValueError("Risk Parity optimization failed to converge.")

    x_val = x.value
    weights = x_val / np.sum(x_val)
    return pd.Series(weights, index=returns_df.columns)


def calculate_diversification_ratio(
    weights: pd.Series, cov_matrix: pd.DataFrame
) -> float:
    """
    Diversification Ratio = (w^T * vol) / sqrt(w^T * cov * w)
    where vol is the vector of individual asset volatilities.
    """
    w = weights.values
    vols = np.sqrt(np.diag(cov_matrix.values))
    weighted_vol_sum = np.dot(w, vols)
    portfolio_vol = np.sqrt(np.dot(w.T, np.dot(cov_matrix.values, w)))
    # NaN never compares less than 1e-8, so a non-finite value slipped through.
    if not np.isfinite(portfolio_vol) or portfolio_vol < 1e-8:
        return 1.0
    return float(weighted_vol_sum / portfolio_vol)


def construct_portfolio(
    returns_dict: Dict[str, pd.Series], method: str = "risk_parity"
) -> Dict[str, Any]:
    """
    Given a dictionary of strategy returns (keyed by factor/strategy ID),
    construct a portfolio and return its weights and aggregate returns.
    """
    # Align dates
    df = pd.DataFrame(returns_dict)
    # Fill missing with 0 temporarily for cov calculation, or dropna?
    # Usually better to dropna to ensure valid cov matrix, but if there's mismatch, maybe fillna(0)
    df_clean = df.dropna()
    if df_clean.empty:
        raise ValueError("No overlapping dates found for the provided returns.")

    effective_method = method
    if method == "equal":
        weights = calculate_equal_weights(df_clean)
    elif method == "inverse_vol":
        weights = calculate_inverse_volatility_weights(df_clean)
    elif method == "risk_parity":
        try:
            weights = calculate_risk_parity_weights(df_clean)
        except Exception:
            weights = calculate_inverse_volatility_weights(df_clean)
            effective_method = "inverse_vol (risk_parity failed)"
    else:
        raise ValueError(f"Unknown portfolio construction method: {method}")

    # Calculate portfolio returns
    # We can use the full df (fillna(0) for missing parts) to compute the actual timeline
    df_full = df.fillna(0.0)
    portfolio_returns = (df_full * weights).sum(axis=1)

    cov_matrix = df_clean.cov()
    div_ratio = calculate_diversification_ratio(weights, cov_matrix)

    return {
        "weights": weights.to_dict(),
        "portfolio_returns": portfolio_returns,
        "diversification_ratio": div_ratio,
        "method": effective_method,
    }
