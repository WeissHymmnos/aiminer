import math
import os
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg", force=True)
from typing import Any, Dict

from langchain_core.prompts import ChatPromptTemplate
from loguru import logger
import matplotlib.pyplot as plt

from aiminer.core.llm import get_llm
from aiminer.core.settings import AiminerSettings, build_settings


def _fmt_metric(value: Any, digits: int = 4) -> str:
    """Render a metric safely: missing/NaN becomes "n/a", never 0.0000."""
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if not math.isfinite(number):
        return "n/a"
    return f"{number:.{digits}f}"


class SummaryAgent:
    """Write a markdown factor report and an equity-curve PNG."""

    def __init__(
        self,
        provider: str = None,
        model: str = None,
        base_url: str = None,
        reasoning_effort: str = None,
        settings: AiminerSettings | None = None,
        results_dir: str | os.PathLike[str] | None = None,
    ):
        self.settings = settings or build_settings(
            {"results_dir": str(results_dir)} if results_dir else None
        )
        self.report_dir = self.settings.report_dir
        self.chart_dir = self.settings.chart_dir
        self.llm = get_llm(
            temperature=0.3,
            provider=provider,
            model_name=model,
            base_url=base_url,
            reasoning_effort=reasoning_effort,
        )
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.chart_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _coerce_returns_series(returns: Any) -> pd.Series:
        if returns is None:
            return pd.Series(dtype=float)
        if isinstance(returns, pd.Series):
            series = returns.copy()
        elif isinstance(returns, dict):
            series = pd.Series(returns, dtype=float)
        else:
            try:
                series = pd.Series(returns, dtype=float)
            except Exception:
                logger.warning(
                    "[SummaryAgent] Could not coerce returns to Series."
                )
                return pd.Series(dtype=float)
        series = pd.to_numeric(series, errors="coerce").dropna()
        try:
            parsed_index = pd.to_datetime(series.index, errors="coerce")
            if not parsed_index.isna().all():
                series.index = parsed_index
        except Exception as exc:
            logger.debug(
                f"_coerce_returns_series: ignoring non-fatal failure: {exc}"
            )
        return series

    def generate_equity_curve(self, returns: pd.Series, factor_id: str) -> str:
        """Plot cumulative returns and save to a file. Returns absolute path or empty string."""
        returns = self._coerce_returns_series(returns)
        if returns is None or (hasattr(returns, "empty") and returns.empty):
            logger.warning(
                f"[SummaryAgent] Empty returns for {factor_id}; skipping equity curve."
            )
            return ""

        plt.figure(figsize=(10, 6))
        cumulative_returns = (1 + returns).cumprod()
        cumulative_returns.plot(
            title=f"Factor Cumulative Returns - {factor_id}", grid=True
        )
        plt.xlabel("Date")
        plt.ylabel("Cumulative Returns")

        chart_path = self.chart_dir / f"{factor_id}_curve.png"
        plt.savefig(chart_path)
        plt.close()
        return str(chart_path.resolve())

    def generate_markdown_report(self, factor_data: Dict[str, Any]) -> str:
        """Write a research report for a single factor."""
        factor_id = factor_data.get("id", "factor_unknown")
        hypothesis = factor_data.get("hypothesis", "N/A")
        code = factor_data.get("code", "N/A")
        metrics = factor_data.get("metrics") or {}
        holdout = factor_data.get("holdout_metrics") or {}
        oos_ic = holdout.get("oos_ic")
        if oos_ic is None:
            oos_ic = metrics.get("oos_ic")
        returns = self._coerce_returns_series(factor_data.get("returns"))
        plot_paths = dict(factor_data.get("plot_paths", {}) or {})
        if returns is not None and not returns.empty:
            plot_paths.setdefault(
                "equity", self.generate_equity_curve(returns, factor_id)
            )

        # Build analysis via LLM
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a senior quantitative research director. Based on the factor hypothesis, code, and metrics, write a concise professional summary in Markdown format. Explain the economic intuition behind the results.",
                ),
                (
                    "user",
                    "Hypothesis: {hypothesis}\nCode: {code}\nMetrics: {metrics}\n\nPlease include an 'Economic Rationale Analysis' section.",
                ),
            ]
        )

        chain = prompt | self.llm
        try:
            analysis = chain.invoke(
                {
                    "hypothesis": hypothesis,
                    "code": code,
                    "metrics": str(metrics),
                }
            ).content
        except Exception as e:
            logger.error(f"Failed to generate LLM summary: {e}")
            analysis = "Economic analysis generation failed."

        # Build chart section with IS/OOS and Layered images
        chart_section = "## 3. Backtest Visualization\n\n"
        if plot_paths.get("equity"):
            chart_section += f"### Cumulative Returns (IS/OOS)\n![Equity Curve]({plot_paths['equity']})\n\n"
        if plot_paths.get("layers"):
            chart_section += f"### Layered Returns (G1-G5)\n![Layered Curves]({plot_paths['layers']})\n\n"
        if not plot_paths:
            chart_section += "_No visualization available._\n\n"

        report_md = (
            f"# Alpha Factor Research Report: {factor_id}\n\n"
            f"## 1. Specification\n"
            f"- **Hypothesis**: {hypothesis}\n"
            f"- **Implementation**: `{code}`\n\n"
            f"## 2. Performance Metrics\n"
            f"| Metric | Value |\n"
            f"| :--- | :--- |\n"
            f"| Information Coefficient (Full IC) | "
            f"{_fmt_metric(metrics.get('information_coefficient'))} |\n"
            f"| Out-of-Sample IC (OOS) | {_fmt_metric(oos_ic)} |\n"
            f"| Rank IC | {_fmt_metric(metrics.get('rank_ic'))} |\n"
            f"| Sharpe Ratio | {_fmt_metric(metrics.get('sharpe'))} |\n"
            f"| Max Drawdown | {_fmt_metric(metrics.get('max_drawdown'))} |\n\n"
            f"{chart_section}"
            f"## 4. Professional Analysis\n"
            f"{analysis}\n"
        )

        report_path = self.report_dir / f"{factor_id}.md"
        with report_path.open("w", encoding="utf-8") as f:
            f.write(report_md)

        return str(Path(report_path).resolve())
