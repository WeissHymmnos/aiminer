"""A stop request must survive late queue records and end as `stopped`."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from aiminer.routers import common as router_common


@pytest.fixture
def run_dir(tmp_path, monkeypatch):
    """Point the run manifest/log paths at a temp dir."""
    run_id = "run_stop_semantics"
    monkeypatch.setattr(router_common, "SWARM_RUN_DIR", tmp_path)
    monkeypatch.setattr(router_common, "_stop_process_tree", lambda pid: None)
    return run_id, tmp_path


def _manifest(run_dir, run_id):
    return router_common._load_json(
        router_common._manifest_path(run_id)
    )


def test_late_running_record_does_not_resurrect_a_stopping_run(run_dir):
    run_id, _ = run_dir
    router_common._write_run_manifest(
        run_id, {"status": "stopping", "stop_requested": True}
    )

    router_common._apply_status_record(
        run_id, {"type": "status", "event": "started", "status": "running"}
    )

    assert _manifest(run_dir, run_id)["status"] == "stopping"


def test_late_running_record_does_not_resurrect_a_finished_run(run_dir):
    run_id, _ = run_dir
    for final in ("completed", "failed", "stopped"):
        router_common._write_run_manifest(run_id, {"status": final})
        router_common._apply_status_record(
            run_id, {"type": "status", "status": "running"}
        )
        assert _manifest(run_dir, run_id)["status"] == final


def test_forward_status_transition_is_still_applied(run_dir):
    run_id, _ = run_dir
    router_common._write_run_manifest(run_id, {"status": "running"})

    router_common._apply_status_record(
        run_id, {"type": "status", "status": "completed"}
    )

    assert _manifest(run_dir, run_id)["status"] == "completed"


def test_stop_requested_marks_an_inactive_run_stopped(run_dir):
    run_id, _ = run_dir
    manifest = {"status": "running", "stop_requested": True, "process_pid": 1}

    assert router_common._normalized_run_status(manifest, is_active=False) == (
        "stopped"
    )
    assert router_common._normalized_run_status(manifest, is_active=True) == (
        "running"
    )


def test_stop_endpoint_records_intent_without_blocking(monkeypatch, run_dir):
    """The HTTP handler must return immediately and persist stop_requested."""
    from fastapi.testclient import TestClient

    from aiminer.api import app

    run_id, _ = run_dir
    router_common._write_run_manifest(
        run_id,
        {"status": "running", "process_pid": 999999999, "started_at": "x"},
    )

    started: list[int] = []

    class _Thread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target, self._args = target, args

        def start(self):
            started.append(1)
            # Do not actually run the killer in the test process.

    monkeypatch.setattr("aiminer.routers.swarm.threading.Thread", _Thread)
    # Pretend the worker is alive both for manifest annotation (common) and for
    # the endpoint itself (swarm's star-imported binding).
    monkeypatch.setattr(
        router_common, "_resolve_active_pid", lambda manifest, state: 4242
    )
    monkeypatch.setattr(
        "aiminer.routers.swarm._resolve_active_pid", lambda manifest, state: 4242
    )

    response = TestClient(app).post(f"/api/swarm/runs/{run_id}/stop")

    assert response.status_code == 200
    assert response.json()["status"] == "stopping"
    manifest = _manifest(run_dir, run_id)
    assert manifest["status"] == "stopping"
    assert manifest["stop_requested"] is True
    assert manifest["stop_requested_at"]
    assert started == [1], "the process-tree kill must run off the request path"


def test_worker_completion_after_stop_is_recorded_as_stopped(run_dir):
    """A pool that dies on SIGTERM must not be reported as a clean `completed`."""
    run_id, _ = run_dir
    router_common._write_run_manifest(
        run_id,
        {"status": "stopping", "stop_requested": True},
    )

    router_common._apply_status_record(
        run_id, {"type": "status", "event": "completed", "status": "completed"}
    )

    assert _manifest(run_dir, run_id)["status"] == "stopped"


def test_failed_worker_surfaces_after_stop_when_it_has_a_reason(run_dir):
    run_id, _ = run_dir
    router_common._write_run_manifest(
        run_id, {"status": "stopping", "stop_requested": True}
    )

    router_common._apply_status_record(
        run_id,
        {
            "type": "status",
            "event": "failed",
            "status": "failed",
            "failure_reason": "worker crashed",
        },
    )

    manifest = _manifest(run_dir, run_id)
    assert manifest["status"] == "failed"
    assert manifest["failure_reason"] == "worker crashed"


def test_manager_skips_evaluation_when_stop_was_requested(
    monkeypatch, tmp_path
):
    """A killed swarm must log cancellation, not a successful completion."""
    import json

    import aiminer.manager as manager

    run_id = "run_manager_stop"
    run_dir = tmp_path / "results" / "swarm_runs"
    run_dir.mkdir(parents=True)
    (run_dir / f"{run_id}.json").write_text(
        json.dumps({"status": "stopping", "stop_requested": True}),
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(manager, "SummaryAgent", MagicMock)

    mirror = manager.PortfolioManager(
        roles=["role_a"], data_backend="local", local_data_path=str(tmp_path)
    )
    mirror.run_id = run_id
    stopped: list[str] = []
    mirror.execution_tracker = MagicMock()
    mirror.execution_tracker.cancel_run.side_effect = (
        lambda run_id, reason=None: stopped.append(reason)
    )
    mirror.execution_tracker.complete_run = MagicMock()
    monkeypatch.setattr(
        mirror,
        "dispatch_tasks",
        lambda log_queue=None: setattr(
            mirror,
            "researchers",
            [{"role_prompt": "role_a", "settings": mirror.settings}],
        ),
    )
    monkeypatch.setattr(
        manager,
        "run_agent_task",
        lambda kwargs: {"role": "role_a", "error": "killed"},
    )
    evaluated: list[int] = []
    monkeypatch.setattr(
        mirror,
        "evaluate_and_combine",
        lambda results: evaluated.append(len(list(results))),
    )
    monkeypatch.setattr(mirror, "evaluate_strategies", lambda: [])

    mirror.run_swarm(parallel=False)

    assert evaluated == [], "evaluation must be skipped for a stopped run"
    assert stopped == ["operator requested stop"]
    mirror.execution_tracker.complete_run.assert_not_called()
    assert mirror.alpha_pool == []
