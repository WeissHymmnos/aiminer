"""Exercise task cancellation and registration across concurrent callers."""

from concurrent.futures import ThreadPoolExecutor
import threading
from types import SimpleNamespace

import pytest

from aiminer.core.task_state import (
    CancellationToken,
    HeartbeatMonitor,
    SwarmRunExecutionTracker,
)


@pytest.mark.parametrize("already_cancelled", [False, True])
def test_cancellation_callbacks_can_reenter_token(already_cancelled):
    token = CancellationToken()
    if already_cancelled:
        token.cancel("stop")
    called = []

    def callback(reason):
        token.cancel("second cancellation")
        token.add_callback(called.append)

    def invoke():
        token.add_callback(callback)
        token.cancel("stop")

    worker = threading.Thread(target=invoke, daemon=True)
    worker.start()
    worker.join(timeout=1)

    assert not worker.is_alive(), "cancellation callback deadlocked"
    assert called == ["stop"]
    assert token.reason == "stop"


@pytest.mark.parametrize("retry", [False, True])
def test_concurrent_idempotent_registration_has_one_winner(tmp_path, retry):
    tracker = SwarmRunExecutionTracker(tmp_path / "runs.db")
    if retry:
        tracker.register_run("previous", idempotency_key="shared-key")
        tracker.fail_run("previous", "retryable failure")
    barrier = threading.Barrier(12)

    def register(index):
        barrier.wait(timeout=5)
        return tracker.register_run(
            f"run_{index}", idempotency_key="shared-key"
        )

    with ThreadPoolExecutor(max_workers=12) as executor:
        outcomes = list(executor.map(register, range(12)))

    winners = [run_id for registered, run_id in outcomes if registered]
    assert len(winners) == 1
    assert {run_id for _, run_id in outcomes} == {winners[0]}


@pytest.mark.parametrize("with_key", [False, True])
def test_retry_clears_previous_attempt_progress_and_metrics(tmp_path, with_key):
    tracker = SwarmRunExecutionTracker(tmp_path / "runs.db")
    key = "retry-key" if with_key else None
    tracker.register_run("previous", idempotency_key=key, total_agents=4)
    tracker.update_progress("previous", completed_agents=3, failed_agents=1)
    tracker.complete_run("previous", metrics={"sharpe": 1.5}, factors_count=7)
    tracker.fail_run("previous", "retryable failure")
    next_id = "retry" if with_key else "previous"

    registered, run_id = tracker.register_run(
        next_id, idempotency_key=key, total_agents=2
    )

    assert registered
    row = tracker.get_run(run_id)
    assert row["status"] == "running"
    assert row["total_agents"] == 2
    assert row["completed_agents"] == 0
    assert row["failed_agents"] == 0
    assert row["factors_count"] == 0
    assert row["metrics_json"] is None
    assert row["ended_at"] is None
    assert row["error_message"] is None


def test_heartbeat_stop_interrupts_long_interval():
    heartbeat_written = threading.Event()
    tracker = SimpleNamespace(
        update_heartbeat=lambda run_id: heartbeat_written.set()
    )
    monitor = HeartbeatMonitor(tracker, "run", interval_seconds=30)
    monitor.start()
    assert heartbeat_written.wait(timeout=1)

    monitor.stop()

    assert not monitor._thread.is_alive()
