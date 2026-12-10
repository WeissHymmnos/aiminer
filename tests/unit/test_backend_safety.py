"""Regression tests for authenticated writes and swarm process cleanup."""

import json
import sqlite3
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from aiminer.routers import admin, common


@pytest.fixture
def admin_client(tmp_path, monkeypatch):
    db_path = tmp_path / "platform.db"
    monkeypatch.setattr(common, "AUTH_DISABLED", False)
    monkeypatch.setattr(common, "AUTH_TOKEN", "review-test-token")
    monkeypatch.setattr(admin, "_finaince_platform_db", lambda: db_path)
    app = FastAPI()
    app.include_router(admin.router)
    with TestClient(app) as client:
        yield client, db_path


@pytest.mark.parametrize(
    "path,body",
    [
        ("/api/v1/promote", {"catalog_id": "factor"}),
        ("/api/v1/review/promotion/approve", {}),
        ("/api/v1/review/promotion/reject", {}),
    ],
)
@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_catalog_writes_require_authentication(admin_client, path, body, token):
    client, db_path = admin_client
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    response = client.post(path, json=body, headers=headers)

    assert response.status_code == 401
    assert not db_path.exists()


def _seed_promotion(db_path, gate_json):
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE promotion_events "
            "(id TEXT PRIMARY KEY, catalog_id TEXT, direction TEXT, "
            "decision TEXT, gate_json TEXT)"
        )
        conn.execute(
            "INSERT INTO promotion_events VALUES (?, ?, ?, ?, ?)",
            ("promotion", "factor", "to_pool", "pending", gate_json),
        )


@pytest.mark.parametrize(
    "gate_json",
    [None, "not-json", "{}", "[]", "null", '{"passed": "false"}'],
)
def test_approval_rejects_missing_or_invalid_gates(admin_client, gate_json):
    client, db_path = admin_client
    _seed_promotion(db_path, gate_json)

    response = client.post(
        "/api/v1/review/promotion/approve",
        json={},
        headers={"Authorization": "Bearer review-test-token"},
    )

    assert response.status_code == 200
    assert response.json()["ok"] is False
    with sqlite3.connect(db_path) as conn:
        assert conn.execute(
            "SELECT decision FROM promotion_events"
        ).fetchone()[0] == "pending"


@pytest.mark.parametrize("header", ["Authorization", "X-API-Key"])
def test_authenticated_approval_accepts_explicit_pass(admin_client, header):
    client, db_path = admin_client
    _seed_promotion(db_path, '{"passed": true, "failures": []}')
    token = "review-test-token"
    if header == "Authorization":
        token = f"Bearer {token}"

    response = client.post(
        "/api/v1/review/promotion/approve",
        json={},
        headers={header: token},
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "approved"
    with sqlite3.connect(db_path) as conn:
        assert conn.execute(
            "SELECT decision FROM promotion_events"
        ).fetchone()[0] == "approved"


@pytest.mark.parametrize(
    "ic,passed",
    [
        (None, False),
        ("bad-metric", False),
        (float("nan"), False),
        (float("inf"), False),
        (float("-inf"), False),
        (0.019, False),
        (0.03, True),
        (-0.03, True),
    ],
)
def test_promotion_requires_finite_ic(admin_client, ic, passed):
    client, db_path = admin_client
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE factor_catalog "
            "(id TEXT PRIMARY KEY, record_json TEXT)"
        )
        conn.execute(
            "INSERT INTO factor_catalog VALUES (?, ?)",
            ("factor", json.dumps({"id": "factor", "metrics": {"ic": ic}})),
        )

    response = client.post(
        "/api/v1/promote",
        json={"catalog_id": "factor"},
        headers={"Authorization": "Bearer review-test-token"},
    )

    assert response.status_code == 200
    gates = response.json()["gates"]
    assert gates["passed"] is passed
    assert ("weak_ic" in gates["failures"]) is not passed


def test_stop_process_tree_kills_child_after_terminate_timeout(monkeypatch):
    actions = []

    def child_wait(timeout):
        raise common.psutil.TimeoutExpired(timeout, pid=200)

    child = SimpleNamespace(
        terminate=lambda: actions.append("child.terminate"),
        wait=child_wait,
        kill=lambda: actions.append("child.kill"),
    )
    parent = SimpleNamespace(
        children=lambda recursive: [child],
        terminate=lambda: actions.append("parent.terminate"),
        wait=lambda timeout: actions.append("parent.wait"),
    )
    monkeypatch.setattr(common.psutil, "Process", lambda pid: parent)

    common._stop_process_tree(100)

    assert actions == [
        "child.terminate",
        "child.kill",
        "parent.terminate",
        "parent.wait",
    ]


def test_role_labels_are_not_rewritten_by_length():
    """Long legitimate roles must keep their label, not become 遗传交叉."""
    from aiminer.core.agent_result import _normalize_role_for_result
    from aiminer.scheduler import _normalize_role

    long_role = "专注财报超预期与公告事件驱动的文本挖掘专家"
    assert len(long_role) > 20
    assert _normalize_role(long_role) == long_role
    assert _normalize_role_for_result(long_role) == long_role

    short_role = "ui-failure-banner-check"
    assert _normalize_role(short_role) == short_role
    assert _normalize_role_for_result(short_role) == short_role


def test_role_labels_are_truncated_instead_of_relabelled():
    from aiminer.core.agent_result import _normalize_role_for_result
    from aiminer.scheduler import _normalize_role

    prompt = "You are an AI Genetic Crossover Expert. " * 20
    for normalizer in (_normalize_role, _normalize_role_for_result):
        label = normalizer(prompt)
        assert label != "遗传交叉"
        assert label.endswith("…")
        assert len(label) <= 80
        assert prompt.startswith(label[:-1].rstrip())


def test_crossover_results_still_carry_the_crossover_label():
    from aiminer.core.agent_result import _normalize_role_for_result
    from aiminer.crossover import CROSSOVER_ROLE, run_crossover_agent

    assert CROSSOVER_ROLE == "遗传交叉"
    result = run_crossover_agent(
        {"hypothesis": "a", "code": "x", "perf_metric": 0.02},
        {"hypothesis": "b", "code": "y", "perf_metric": 0.03},
        run_id="run_test",
        kwargs={"max_iterations": 1},
        run_task_fn=lambda kwargs: {
            "role": _normalize_role_for_result(kwargs["role_prompt"]),
            "perf_metric": 0.01,
        },
    )
    # The explicit label from run_crossover_agent wins over the raw prompt.
    assert result["role"] == CROSSOVER_ROLE
