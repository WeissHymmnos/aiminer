"""The qlib child must not report simulated metrics as a successful run."""

from aiminer.core import qlib_child


class _FakeEvaluator:
    def __init__(self, **kwargs):
        self.ic = 0.0
        self.rankic = 0.0
        self.oos_ic = None
        self.sharpe = 0.0
        self.max_dd = 0.0
        self.daily_returns = {}
        self.is_simulated = False

    def run(self):
        return None


def _patch(monkeypatch, evaluator):
    monkeypatch.setattr(
        "aiminer.core.evaluator_factory.build_evaluator",
        lambda **kwargs: evaluator,
    )
    return lambda req: qlib_child.run_request(req)


def test_simulated_evaluation_is_not_ok(monkeypatch):
    evaluator = _FakeEvaluator()
    evaluator.is_simulated = True
    evaluator.daily_returns = {"2024-01-01": 0.01}
    run = _patch(monkeypatch, evaluator)

    result = run({"expression": "Rank($close)", "data_backend": "local"})

    assert result["ok"] is False
    assert result["error"] == "simulated_metrics"
    assert result["metrics"]["is_simulated"] is True


def test_real_evaluation_with_returns_is_ok(monkeypatch):
    evaluator = _FakeEvaluator()
    evaluator.daily_returns = {"2024-01-01": 0.01, "2024-01-02": -0.005}
    run = _patch(monkeypatch, evaluator)

    result = run({"expression": "Rank($close)", "data_backend": "local"})

    assert result["ok"] is True
    assert result["metrics"]["is_simulated"] is False
    assert result["metrics"]["rows"] == 2


def test_empty_returns_is_not_ok(monkeypatch):
    evaluator = _FakeEvaluator()
    run = _patch(monkeypatch, evaluator)

    result = run({"expression": "Rank($close)", "data_backend": "local"})

    assert result["ok"] is False
    assert result["error"] == "empty_or_missing_ic"
