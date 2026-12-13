"""The hermes runner must never signal a recycled PID."""

import scripts.hermes_auto_runner as runner


def test_pid_ownership_recognises_the_manager(monkeypatch):
    monkeypatch.setattr(
        runner,
        "_pid_cmdline",
        lambda pid: "python -m aiminer.manager --run-id hermes_auto_x",
    )

    assert runner._pid_owns_runner(4242, {"run_id": "hermes_auto_x"}) is True


def test_pid_ownership_rejects_a_recycled_pid(monkeypatch):
    """A process that started after our child is definitely not ours."""
    monkeypatch.setattr(
        runner, "_pid_cmdline", lambda pid: "/usr/bin/postgres -D /var/lib/pg"
    )
    monkeypatch.setattr(runner, "_pid_started_at", lambda pid: 2_000_000_000.0)
    state = {
        "run_id": "hermes_auto_x",
        "started_at": "2024-01-01T00:00:00+08:00",
    }

    assert runner._pid_owns_runner(4242, state) is False


def test_pid_ownership_is_unknown_without_reuse_evidence(monkeypatch):
    monkeypatch.setattr(
        runner, "_pid_cmdline", lambda pid: "/usr/bin/postgres -D /var/lib/pg"
    )
    monkeypatch.setattr(runner, "_pid_started_at", lambda pid: None)

    assert runner._pid_owns_runner(4242, {}) is None


def test_pid_ownership_matches_a_recorded_custom_command(monkeypatch):
    """Custom AIMINER_HERMES_COMMAND wrappers must still be recognised."""
    monkeypatch.setattr(
        runner,
        "_pid_cmdline",
        lambda pid: "bash nightly.sh --iterations 3",
    )
    state = {"command": ["bash", "nightly.sh", "--iterations", "3"]}

    assert runner._pid_owns_runner(4242, state) is True


def test_pid_started_at_reads_proc_for_the_current_process():
    import os
    import time

    started = runner._pid_started_at(os.getpid())
    if started is None:
        return  # non-Linux: /proc is unavailable, nothing to verify

    assert abs(time.time() - started) < 3600


def test_pid_ownership_is_unknown_when_proc_is_unreadable(monkeypatch):
    monkeypatch.setattr(runner, "_pid_cmdline", lambda pid: None)

    assert runner._pid_owns_runner(4242, {}) is None


def test_active_pid_forgets_a_recycled_pid(monkeypatch):
    saved = {}
    monkeypatch.setattr(runner, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(
        runner, "_pid_owns_runner", lambda pid, state=None: False
    )
    monkeypatch.setattr(runner, "_save_state", saved.update)
    state = {"pid": 4242, "run_id": "hermes_auto_x"}

    assert runner._active_pid(state) is None
    assert "pid" not in state


def test_stop_refuses_to_signal_an_unverifiable_pid(monkeypatch, capsys):
    monkeypatch.setattr(runner, "_load_state", lambda: {"pid": 4242})
    monkeypatch.setattr(runner, "_active_pid", lambda state=None: 4242)
    monkeypatch.setattr(
        runner, "_pid_owns_runner", lambda pid, state=None: None
    )

    def _must_not_signal(*_args, **_kwargs):
        raise AssertionError("stop must not signal an unverified pid")

    monkeypatch.setattr(runner.os, "killpg", _must_not_signal)

    assert runner.stop() == 1
    assert "refusing to stop" in capsys.readouterr().err
