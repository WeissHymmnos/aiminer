import json
import math
import os
import re
from typing import List, Optional

from loguru import logger
import numpy as np
import pandas as pd

from .combo import WeightCalculator

# import warnings
# warnings.filterwarnings("ignore")


def zscore(df: pd.DataFrame) -> pd.DataFrame:
    means = df.mean(axis=0, skipna=True)
    stds = df.std(axis=0, skipna=True, ddof=0).replace(0, np.nan)
    stds[stds < 1e-8] = 1
    return df.sub(means, axis="columns").div(stds, axis="columns")


def resolve_qlib_data_path(
    region: str, explicit_path: str | None = None
) -> str:
    default_data_path = (
        "~/.qlib/qlib_data/us_data"
        if region == "us"
        else "~/.qlib/qlib_data/cn_data"
    )
    region_env = "QLIB_US_DATA_PATH" if region == "us" else "QLIB_CN_DATA_PATH"
    return (
        explicit_path
        or os.getenv(region_env)
        or os.getenv("QLIB_DATA_PATH")
        or default_data_path
    )


class AlphaEval:
    def __init__(
        self,
        factor_expressions: List[str],
        weights: Optional[List[float]] = None,
        train_start_date: str = "2010-01-01",
        train_end_date: str = "2016-12-31",
        test_start_date: str = "2017-01-01",
        test_end_date: str = "2020-10-31",
        instruments: Optional[List[str]] = None,
        daily_normalize: bool = True,
        market_profile: str = "cn_stock",
        qlib_market: str | None = None,
        qlib_region: str | None = None,
        qlib_data_path: str | None = None,
    ):
        from qlib import auto_init
        from qlib.data import D

        self.alphacombo = None
        self.factor_expressions = factor_expressions
        self.train_start_date = train_start_date
        self.train_end_date = train_end_date
        self.test_start_date = test_start_date
        self.test_end_date = test_end_date
        self.daily_normalize = daily_normalize
        self.market_profile = market_profile

        region = qlib_region or ("us" if market_profile == "us_stock" else "cn")
        qlib_data_path = resolve_qlib_data_path(region, qlib_data_path)
        expanded_path = os.path.expanduser(qlib_data_path)

        if not os.path.exists(expanded_path):
            import logging

            logging.getLogger(__name__).warning(
                f"Qlib data path does not exist: {expanded_path}. Qlib features may fail."
            )
        else:
            auto_init(provider_uri=expanded_path, region=region)
            from aiminer.core.qlib_custom_ops import register_custom_ops

            register_custom_ops()

        if instruments is not None:
            self.instruments = instruments
        else:
            self.instruments = D.instruments(
                market=qlib_market or ("sp500" if region == "us" else "csi300")
            )

        self._D = D

        if weights is not None:
            self.weights = weights
        elif len(self.factor_expressions) == 1:
            self.weights = [1.0]
        else:
            self.weights = WeightCalculator(
                self.factor_expressions,
                train_start_date,
                train_end_date,
                instruments,
            ).fit()

        self.label_expr = "Ref($close, -1)/$close - 1"

    def fetch_data(self):
        from qlib.data.data import LocalDatasetProvider

        # Resolve package path dynamically for Qlib inst_processors
        noise_mod = (
            f"{__package__}.noise_proc"
            if __package__
            else "aiminer.core.alphaeval.noise_proc"
        )

        self.factor_data = self._D.features(
            self.instruments,
            self.factor_expressions,
            start_time=self.test_start_date,
            end_time=self.test_end_date,
            freq="day",
        )
        self.factor_data.replace([np.inf, -np.inf], np.nan, inplace=True)
        logger.info("Factor data done.")
        df = self._D.features(
            instruments=["SH000300"],
            fields=["$close"],
            start_time=self.train_start_date,
            end_time=self.train_end_date,
            freq="day",
        )

        close = df["$close"].droplevel("instrument")
        close = close.dropna()
        close = (close - close.min()) / (close.max() - close.min())
        variance = close.dropna().var(ddof=1)
        logger.info("Noise Var done.")
        provider = LocalDatasetProvider()
        self.noise_factor_data1 = provider.dataset(
            instruments=self.instruments,
            fields=self.factor_expressions,
            start_time=self.test_start_date,
            end_time=self.test_end_date,
            freq="day",
            inst_processors=[
                {
                    "class": f"{noise_mod}.NoiseInjection",
                    "kwargs": {"var": variance},
                }
            ],
        )
        self.noise_factor_data1.replace([np.inf, -np.inf], np.nan, inplace=True)
        logger.info("Noise data1 done.")
        self.noise_factor_data2 = provider.dataset(
            instruments=self.instruments,
            fields=self.factor_expressions,
            start_time=self.test_start_date,
            end_time=self.test_end_date,
            freq="day",
            inst_processors=[
                {
                    "class": f"{noise_mod}.NoiseInjection_t",
                    "kwargs": {"var": variance, "dof": 3},
                }
            ],
        )
        self.noise_factor_data2.replace([np.inf, -np.inf], np.nan, inplace=True)
        logger.info("Noise data2 done.")
        self.label_data = self._D.features(
            self.instruments,
            [self.label_expr],
            start_time=self.test_start_date,
            end_time=self.test_end_date,
            freq="day",
        )
        self.label_data.columns = ["label"]

        if self.daily_normalize:
            self.factor_data = (
                self.factor_data.groupby(level="datetime", group_keys=False)
                .apply(zscore)
                .replace([np.inf, -np.inf], np.nan)
                .replace(np.nan, 0)
            )

            self.noise_factor_data1 = (
                self.noise_factor_data1.groupby(
                    level="datetime", group_keys=False
                )
                .apply(zscore)
                .replace([np.inf, -np.inf], np.nan)
                .replace(np.nan, 0)
            )

            self.noise_factor_data2 = (
                self.noise_factor_data2.groupby(
                    level="datetime", group_keys=False
                )
                .apply(zscore)
                .replace([np.inf, -np.inf], np.nan)
                .replace(np.nan, 0)
            )

        self.alphacombo = self.factor_data.dot(self.weights)
        self.alphacombo = self.alphacombo.to_frame(name="alphacombo")

        self.noisecombo1 = self.noise_factor_data1.dot(self.weights)
        self.noisecombo1 = self.noisecombo1.to_frame(name="noisecombo1")

        self.noisecombo2 = self.noise_factor_data2.dot(self.weights)
        self.noisecombo2 = self.noisecombo2.to_frame(name="noisecombo2")

    def calculate_pnl(self) -> None:
        if self.alphacombo is None:
            self.fetch_data()
        all_data = self.alphacombo.join(self.label_data, how="inner").dropna()
        all_data.columns = ["factor", "label"]
        records = []
        prev_longs: Optional[set] = None
        prev_shorts: Optional[set] = None

        for date, group in all_data.groupby(level="datetime"):
            f = group["factor"]
            l = group["label"]

            long_cut = f.quantile(1 - 0.2)
            short_cut = f.quantile(0.2)

            longs = set(f[f >= long_cut].index.get_level_values("instrument"))
            shorts = set(f[f <= short_cut].index.get_level_values("instrument"))

            long_ret = l[f >= long_cut].mean()
            short_ret = -l[f <= short_cut].mean()
            pnl = (long_ret + short_ret) / 2
            market_mean = l.mean()

            if prev_longs is None:
                turnover = float("nan")
            else:
                long_out = prev_longs - longs
                long_in = longs - prev_longs
                short_out = prev_shorts - shorts
                short_in = shorts - prev_shorts
                trades = (
                    len(long_out)
                    + len(long_in)
                    + len(short_out)
                    + len(short_in)
                )
                denom = len(prev_longs) + len(prev_shorts)
                turnover = trades / denom if denom > 0 else float("nan")

            # 0.15% per unit of turnover. `bool(float("nan"))` is True, so a
            # bare truthiness check charged NaN on the first day (no previous
            # holdings) and poisoned the whole PnL series.
            cost = (
                turnover * 0.0015
                if turnover and not math.isnan(turnover)
                else 0.0
            )
            pnl = pnl - cost
            records.append((date, pnl, turnover, market_mean))
            prev_longs, prev_shorts = longs, shorts

        pnl_df = pd.DataFrame(
            records, columns=["datetime", "pnl", "turnover", "market_mean"]
        ).set_index("datetime")
        self.pnl = pnl_df.sort_index()

    def calculate_covariance_entropy(self) -> None:
        if not self.daily_normalize:
            clean_df = (
                self.factor_data.groupby(level="datetime", group_keys=False)
                .apply(zscore)
                .replace([np.inf, -np.inf], np.nan)
                .replace(np.nan, 0)
            )
        else:
            clean_df = self.factor_data.dropna(how="any")
        mat = clean_df.values
        if mat.shape[0] < 2:
            raise ValueError(
                "After discarding NaN, the number of samples is insufficient."
            )

        C = np.cov(mat, rowvar=False)
        self.covariance = C
        eigs = np.linalg.eigvalsh(C)
        eigs = np.clip(eigs, a_min=0, a_max=None)
        total = eigs.sum()
        if total <= 0:
            self.diversity = np.nan
            return
        p = eigs / total
        p = p[p > 0]
        self.diversity = -(p * np.log(p)).sum()
        n_factors = len(self.factor_expressions)
        # log(1) == 0: a single-factor set has no diversity to normalise by.
        if n_factors > 1:
            self.diversity = self.diversity / np.log(n_factors)

    def LLM_scores(
        self,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> None:
        from aiminer.core.llm import get_llm

        llm = get_llm(temperature=temperature, model_name=model)

        prompt = (
            "Below is a set of quantitative factor expressions designed using qlib syntax. "
            "Please score each factor from 50 to 100 based on the rationality of financial market logic (full score), and provide the corresponding logical explanation. "
            "When scoring, differences in scores can be larger: logical factors can receive very high scores, and vice versa. "
            "We also prefer longer factors, as this aligns with the goal of automated search.\n\n"
            f"Factor list: {self.factor_expressions}\n\n"
            "Please return **a pure JSON array only**, without any Markdown code blocks. "
            "The array length should match the factor list, and each element should be an object containing:\n"
            "  - factor: the factor expression\n"
            "  - score: numeric score (0–100)\n"
            "  - explanation: a brief logical explanation\n"
        )

        resp = llm.invoke(prompt)
        text = resp.content.strip()

        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)

        m = re.search(r"(\[\s*[\s\S]*\s*\])", text)
        if m:
            text = m.group(1)

        try:
            results = json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"Cannot be parsed as JSON: {text!r}") from e

        self.llm_scores = []
        self.llm_explanations = []

        if not isinstance(results, list) or len(results) != len(
            self.factor_expressions
        ):
            raise ValueError(
                f"Result numbers ({len(results)}) and factor numbers ({len(self.factor_expressions)}) not matched."
            )

        for idx, item in enumerate(results, start=1):
            if not all(k in item for k in ("factor", "score", "explanation")):
                raise ValueError(f"The {idx} item is missing a field: {item!r}")

            score = float(item["score"])
            score = max(0.0, min(100.0, score))
            self.llm_scores.append(score)
            self.llm_explanations.append(item["explanation"])

        self.llm_avg_score = (
            sum(self.llm_scores) / len(self.llm_scores)
            if self.llm_scores
            else 0.0
        )

    def run(self):
        if self.alphacombo is None:
            self.fetch_data()

        all_data = (
            self.alphacombo.join(self.label_data, how="inner")
            .join(self.noisecombo1, how="inner")
            .join(self.noisecombo2, how="inner")
            .dropna()
        )
        all_data.columns = ["factor", "label", "noisy1", "noisy2"]
        ic_series = all_data.groupby(level="datetime").apply(
            lambda x: x["factor"].corr(x["label"])
        )
        rank_ic_series = all_data.groupby(level="datetime").apply(
            lambda x: x["factor"].rank().corr(x["label"].rank())
        )
        pfs1_series = all_data.groupby(level="datetime").apply(
            lambda x: x["factor"].corr(x["noisy1"])
        )
        pfs2_series = all_data.groupby(level="datetime").apply(
            lambda x: x["factor"].corr(x["noisy2"])
        )

        factor_mat = self.alphacombo.reset_index().pivot(
            index="datetime", columns="instrument", values="alphacombo"
        )
        ranks = factor_mat.rank(axis=1)
        probs = ranks.div(ranks.sum(axis=1), axis=0)
        probs_prev = probs.shift(1)
        eps = 1e-8
        kl = (probs * np.log((probs + eps) / (probs_prev + eps))).sum(axis=1)
        rre_series = kl.dropna()
        rre_series = 1 / (1 + rre_series)
        self.ic = round(ic_series.mean(), 3)
        self.rankic = round(rank_ic_series.mean(), 3)
        self.rre = (
            round(rre_series.mean(), 3) if len(rre_series) > 0 else np.nan
        )
        self.pfs1 = round(pfs1_series.mean(), 6)
        self.pfs2 = round(pfs2_series.mean(), 6)

        self.calculate_covariance_entropy()
        self.LLM_scores()

    def summary(self):
        logger.info(f"IC: {self.ic}")
        logger.info(f"RankIC: {self.rankic}")
        logger.info(f"RRE: {self.rre}")
        logger.info(f"PFS1: {self.pfs1}")
        logger.info(f"PFS2: {self.pfs2}")
        logger.info(f"Diversity: {self.diversity}")
        logger.info(f"LLM: {self.llm_avg_score}")

    def run_single_factor(self):
        if self.alphacombo is None:
            self.fetch_data()
        logger.info("Finish fetching data.")
        self.LLM_scores()
        res = []
        for i, f in enumerate(self.factor_expressions):
            logger.debug(i)
            try:
                data = self.factor_data[[f]].copy()
                data.columns = ["factor"]
                noise1 = self.noise_factor_data1[[f]].copy()
                noise1.columns = ["noisy1"]
                noise2 = self.noise_factor_data2[[f]].copy()
                noise2.columns = ["noisy2"]
                all_data = (
                    data.join(self.label_data, how="inner")
                    .join(noise1, how="inner")
                    .join(noise2, how="inner")
                    .dropna()
                )
                ic_series = all_data.groupby(level="datetime").apply(
                    lambda x: x["factor"].corr(x["label"])
                )
                rank_ic_series = all_data.groupby(level="datetime").apply(
                    lambda x: x["factor"].rank().corr(x["label"].rank())
                )
                pfs1_series = all_data.groupby(level="datetime").apply(
                    lambda x: x["factor"].corr(x["noisy1"])
                )
                pfs2_series = all_data.groupby(level="datetime").apply(
                    lambda x: x["factor"].corr(x["noisy2"])
                )

                factor_mat = data.reset_index().pivot(
                    index="datetime", columns="instrument", values="factor"
                )
                ranks = factor_mat.rank(axis=1)
                probs = ranks.div(ranks.sum(axis=1), axis=0)
                probs_prev = probs.shift(1)
                eps = 1e-8
                kl = (probs * np.log((probs + eps) / (probs_prev + eps))).sum(
                    axis=1
                )
                rre_series = kl.dropna()
                rre_series = 1 / (1 + rre_series)
                ic = round(ic_series.mean(), 3)
                rankic = round(rank_ic_series.mean(), 3)
                rre = (
                    round(rre_series.mean(), 3)
                    if len(rre_series) > 0
                    else np.nan
                )
                pfs1 = round(pfs1_series.mean(), 6)
                pfs2 = round(pfs2_series.mean(), 6)
                res.append(
                    {
                        "factor": f,
                        "ic": ic,
                        "rankic": rankic,
                        "RRE": rre,
                        "PFS1": pfs1,
                        "PFS2": pfs2,
                        "LLM": self.llm_scores[i],
                    }
                )
            except Exception as e:
                logger.error(f"{f}, error: {e}")

        return res
