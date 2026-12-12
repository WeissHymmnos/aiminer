import unittest

from aiminer.core.evaluator_factory import evaluation_config_from_mapping


class TestEvaluatorFactoryConfig(unittest.TestCase):
    def test_config_normalizes_profiles(self):
        config = evaluation_config_from_mapping(
            {
                "data_backend": "local",
                "market_mode": "mixed",
                "market_profile": "us_stock",
                "market_profiles": ["cn_stock", "us_stock"],
                "local_data_path": "/tmp/demo",
            }
        )
        self.assertEqual(config.data_backend, "local")
        self.assertEqual(config.market_profile, "us_stock")
        self.assertEqual(config.market_profiles[0], "us_stock")


def test_explicit_zero_overrides_survive_config_mapping():
    """impact_gamma=0 / portfolio_value=0 are valid and must not be defaulted."""
    from aiminer.core.evaluator_factory import evaluation_config_from_mapping

    config = evaluation_config_from_mapping(
        {
            "data_backend": "local",
            "evaluation_engine": "pandas",
            "market_mode": "single",
            "market_profile": "cn_stock",
            "impact_gamma": 0.0,
            "portfolio_value": 0,
        }
    )

    assert config.impact_gamma == 0.0
    assert config.portfolio_value == 0.0


def test_explicit_market_is_kept_in_config():
    from aiminer.core.evaluator_factory import evaluation_config_from_mapping

    config = evaluation_config_from_mapping(
        {"data_backend": "ricequant", "market": "000905.XSHG"}
    )

    assert config.market == "000905.XSHG"


def test_build_evaluator_honours_explicit_market():
    from aiminer.core.evaluator_factory import (
        build_evaluator,
        evaluation_config_from_mapping,
    )

    config = evaluation_config_from_mapping(
        {
            "data_backend": "ricequant",
            "evaluation_engine": "pandas",
            "market_mode": "single",
            "market_profile": "cn_stock",
            "market": "000905.XSHG",
        }
    )
    evaluator = build_evaluator(
        factor_expressions=["Rank($close)"],
        config=config,
        skip_auth=True,
    )

    assert evaluator.market == "000905.XSHG"
