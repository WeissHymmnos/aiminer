from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / "results" / "hermes_runner"
STATE_PATH = STATE_DIR / "state.json"
LOG_DIR = ROOT / "logs"
BEIJING_TZ = ZoneInfo("Asia/Shanghai")
DEFAULT_PYTHON = os.getenv("AIMINER_PYTHON")
if not DEFAULT_PYTHON:
    conda_python = Path("/home/wh/.conda/envs/aiminer/bin/python")
    DEFAULT_PYTHON = (
        str(conda_python) if conda_python.exists() else sys.executable
    )

DEFAULT_COMMAND = [
    DEFAULT_PYTHON,
    "-m",
    "aiminer.manager",
    "--iterations",
    "300",
    "--mode",
    "ricequant",
    "--data-backend",
    "local",
    "--engine",
    "polars",
    "--llm-provider",
    "openai",
    "--llm-model",
    "ox-alpha-free",
    "--llm-base-url",
    "https://opencode.ai/zen/go/v1",
    "--market-start",
    "2015-01-01",
    "--market-end",
    "2020-12-01",
    "--roles",
    "期限结构专家",
    "资金流专家",
    "波动率专家",
    "量价背离专家",
    "隔夜跳空专家",
    "尾盘行为专家",
    "振幅结构专家",
    "周内效应专家",
    "情绪面专家",
    "流动性专家",
    "均值回归专家",
    "统计套利专家",
    "基本面套利专家",
    "反转专家",
    "行业轮动专家",
    "高频量价专家",
    "--parallel",
    "--swarm-executor",
    "thread",
    "--swarm-global-timeout-seconds",
    "2400",
]


def _now() -> datetime:
    return datetime.now(BEIJING_TZ)


def _load_state() -> dict[str, Any]:
    try:
        with STATE_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError:
        return {}


def _save_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = STATE_PATH.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2, sort_keys=True)
    tmp_path.replace(STATE_PATH)


def _pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        with open(f"/proc/{pid}/stat") as f:
            state = f.read().split()[2]
        return state not in ("Z", "x", "X")
    except ProcessLookupError:
        return False
    except PermissionError:
        try:
            with open(f"/proc/{pid}/stat") as f:
                state = f.read().split()[2]
            return state not in ("Z", "x", "X")
        except Exception:
            return True
    except Exception:
        return False


def _pid_cmdline(pid: int) -> str | None:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None
    return raw.replace(b"\x00", b" ").decode("utf-8", "replace")


_RUNNER_MARKERS = (
    "aiminer.manager",
    "manager.py",
    "aiminer.main",
    "main.py",
    "hermes",
)


def _pid_started_at(pid: int) -> float | None:
    """Epoch seconds when `pid` started (Linux /proc), or None."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(
            encoding="utf-8", errors="replace"
        )
        # Field 22 (1-based) is starttime in clock ticks since boot. Split on
        # the last ')' because comm may contain spaces/parentheses.
        start_ticks = int(stat.rsplit(")", 1)[1].split()[19])
        btime = next(
            int(line.split()[1])
            for line in Path("/proc/stat")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.startswith("btime ")
        )
        hz = os.sysconf("SC_CLK_TCK")
        return btime + start_ticks / float(hz)
    except (OSError, ValueError, StopIteration, IndexError):
        return None


def _recorded_start_epoch(state: dict[str, Any]) -> float | None:
    raw = state.get("started_at")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw)).timestamp()
    except ValueError:
        return None


def _pid_owns_runner(
    pid: int, state: dict[str, Any] | None = None
) -> bool | None:
    """True/False when the pid is (not) our runner; None when unknown.

    state.json keeps the pid after an unclean death and the OS may recycle
    it. Signalling an unverified pid group could kill an unrelated service,
    so ownership is checked before anything is sent. `None` means "cannot
    tell" — callers must not signal in that case.
    """
    cmdline = _pid_cmdline(pid)
    if cmdline is None:
        return None
    state = state or {}
    if any(marker in cmdline for marker in _RUNNER_MARKERS):
        return True
    run_id = str(state.get("run_id") or "")
    if run_id and run_id in cmdline:
        return True
    # Custom AIMINER_HERMES_COMMAND: compare the recorded argv head, so a
    # wrapper script (e.g. `bash run_hermes.sh`) still matches.
    recorded = state.get("command")
    if isinstance(recorded, (list, tuple)):
        head = [str(part) for part in recorded[:3] if str(part)]
        if head and all(part in cmdline for part in head):
            return True
    # Positive evidence of PID reuse: the process started after our child.
    started_state = _recorded_start_epoch(state)
    started_pid = _pid_started_at(pid)
    if (
        started_state is not None
        and started_pid is not None
        and started_pid > started_state + 120
    ):
        return False
    return None


def _active_pid(state: dict[str, Any] | None = None) -> int | None:
    state = state if state is not None else _load_state()
    pid = state.get("pid")
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if not _pid_alive(pid):
        return None
    owns = _pid_owns_runner(pid, state)
    if owns is False:
        # Recycled pid: forget it instead of refusing to start (or killing it).
        state.pop("pid", None)
        _save_state(state)
        return None
    # `None` (cannot verify) keeps the pid: starting a duplicate would be
    # worse, and `stop` will refuse to signal it.
    return pid


def _in_auto_window(now: datetime | None = None) -> bool:
    current = now or _now()
    return 0 <= current.hour < 8


def _current_window_end(now: datetime | None = None) -> datetime:
    current = now or _now()
    end = current.replace(hour=8, minute=0, second=0, microsecond=0)
    if current >= end:
        end += timedelta(days=1)
    return end


def _paused(state: dict[str, Any], now: datetime | None = None) -> bool:
    raw = state.get("pause_until")
    if not raw:
        return False
    try:
        pause_until = datetime.fromisoformat(str(raw))
    except ValueError:
        return False
    if pause_until.tzinfo is None:
        pause_until = pause_until.replace(tzinfo=BEIJING_TZ)
    if (now or _now()) >= pause_until:
        state.pop("pause_until", None)
        _save_state(state)
        return False
    return True


def _apply_model_for_mode(command: list[str], mode: str) -> list[str]:
    """Keep the configured --llm-model; mode-based swap removed (ox-alpha)."""
    return list(command)


def _command_from_args(extra_args: list[str] | None = None) -> list[str]:
    if extra_args:
        if extra_args[0] == "--":
            extra_args = extra_args[1:]
        return extra_args

    raw = os.getenv("AIMINER_HERMES_COMMAND")
    if raw:
        import shlex

        return shlex.split(raw)
    return list(DEFAULT_COMMAND)


def _run_id_for_mode(mode: str, state: dict[str, Any]) -> str:
    stamp = _now().strftime("%Y%m%d_%H%M%S")
    if mode == "auto":
        return f"hermes_auto_{stamp}"
    return f"hermes_manual_{stamp}"


def _with_run_id(command: list[str], run_id: str) -> list[str]:
    if "--run-id" in command:
        return command
    if not any(
        Path(part).name == "manager.py" or part == "aiminer.manager"
        for part in command
    ):
        return command
    return [*command, "--run-id", run_id]


def _load_project_env_overrides() -> dict[str, str]:
    """Parse ROOT/.env so child processes get these values even when the
    parent shell exports conflicting vars (load_dotenv does not override)."""
    overrides: dict[str, str] = {}
    env_file = ROOT / ".env"
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip("'\"")
            if key:
                overrides[key] = value
    except OSError:
        pass
    return overrides


def start(mode: str, extra_args: list[str] | None = None) -> int:
    state = _load_state()
    pid = _active_pid(state)
    if pid:
        print(f"already running pid={pid}")
        return 0

    state.pop("pause_until", None)
    run_id = _run_id_for_mode(mode, state)
    command = _apply_model_for_mode(
        _with_run_id(_command_from_args(extra_args), run_id), mode
    )
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = _now().strftime("%Y%m%d_%H%M%S")
    log_path = LOG_DIR / f"hermes_{mode}_{stamp}.log"
    log_fh = log_path.open("ab")

    child_env = os.environ.copy()
    src_path = str(ROOT / "src")
    existing_pp = child_env.get("PYTHONPATH")
    child_env["PYTHONPATH"] = (
        f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
    )
    # Project .env wins over inherited shell vars (e.g. stale OpenAI_KEY)
    child_env.update(_load_project_env_overrides())
    # 并发限流热修复: local embedding(1.3GB) + Chroma Rust HNSW 多线程并发会 segfault/zombie
    # ThreadPool 同进程 16线程仍会打满, 限 4 并发最稳 (process 模式 manager 已 cap 4, thread 需额外 env)
    child_env.setdefault("AIMINER_MAX_WORKERS_PER_SWARM", "4")
    child_env.setdefault("OMP_NUM_THREADS", "1")
    child_env.setdefault("POLARS_MAX_THREADS", "1")
    child_env.setdefault("TOKENIZERS_PARALLELISM", "false")
    # Chroma 1.5.5 在 631 docs 时查询挂死 (Retrieving hybrid context 卡 60s), 临时禁用 RAG/Wiki 以保生产
    # 后台 Codex 已修复 rag.py 加锁, 但 bge-large 的 HNSW 仍可能在 file lock 残留时 hang, 先走无 RAG 路径
    child_env.setdefault("AIMINER_DISABLE_CHROMA", "1")

    process = subprocess.Popen(
        command,
        cwd=str(ROOT),
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env=child_env,
    )
    state.update(
        {
            "pid": process.pid,
            "mode": mode,
            "run_id": run_id,
            "run_date": _now().strftime("%Y%m%d"),
            "command": command,
            "log_path": str(log_path.relative_to(ROOT)),
            "started_at": _now().isoformat(),
            "updated_at": _now().isoformat(),
        }
    )
    _save_state(state)
    print(
        f"started pid={process.pid} mode={mode} log={log_path.relative_to(ROOT)}"
    )
    return 0


def stop(*, pause: bool = True, force: bool = False) -> int:
    state = _load_state()
    pid = _active_pid(state)
    if not pid:
        if pause and _in_auto_window():
            state["pause_until"] = _current_window_end().isoformat()
            _save_state(state)
        print("not running")
        return 0

    owns = _pid_owns_runner(pid, state)
    if owns is False:
        state.pop("pid", None)
        _save_state(state)
        print(f"stale pid={pid} is not an AIMiner manager; state cleared")
        return 0
    if owns is None:
        # Cannot verify: never blind-kill, and never pretend it stopped.
        print(
            f"refusing to stop pid={pid}: cannot verify it belongs to AIMiner.\n"
            f"If the run is dead, remove 'pid' from {STATE_PATH} manually.",
            file=sys.stderr,
        )
        return 1

    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        pass
    except PermissionError:
        os.kill(pid, sig)
    except OSError:
        os.kill(pid, sig)

    deadline = time.monotonic() + (1 if force else 20)
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            break
        time.sleep(0.5)

    if _pid_alive(pid) and not force:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    state.pop("pid", None)
    state["stopped_at"] = _now().isoformat()
    state["updated_at"] = _now().isoformat()
    if pause and _in_auto_window():
        state["pause_until"] = _current_window_end().isoformat()
    _save_state(state)
    print(f"stopped pid={pid}")
    return 0


def resume(extra_args: list[str] | None = None) -> int:
    state = _load_state()
    state.pop("pause_until", None)
    _save_state(state)
    return start("manual", extra_args=extra_args)


def status() -> int:
    state = _load_state()
    pid = _active_pid(state)
    paused = _paused(state)
    payload = {
        "running": bool(pid),
        "pid": pid,
        "mode": state.get("mode"),
        "run_id": state.get("run_id"),
        "auto_window": _in_auto_window(),
        "pause_until": state.get("pause_until"),
        "paused": paused,
        "log_path": state.get("log_path"),
        "started_at": state.get("started_at"),
        "now_beijing": _now().isoformat(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _dump_errors_to_daily_log():
    """Append new errors/warnings from latest log to results/error_log_YYYYMMDD.txt"""
    try:
        log_files = sorted(
            LOG_DIR.glob("hermes_*.log"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not log_files:
            return
        log = log_files[0]
        errlog = (
            ROOT
            / "results"
            / f"error_log_{datetime.now(BEIJING_TZ).strftime('%Y%m%d')}.txt"
        )
        errlog.parent.mkdir(parents=True, exist_ok=True)

        existing = set()
        if errlog.exists():
            existing = set(errlog.read_text().splitlines())

        pattern = re.compile(
            r"error|traceback|warning|failed|timeout", re.IGNORECASE
        )
        new_lines = []
        for line in log.read_text(errors="replace").splitlines():
            if (
                pattern.search(line)
                and "INFO" not in line
                and line not in existing
            ):
                new_lines.append(line)

        if new_lines:
            with open(errlog, "a") as f:
                f.write("\n".join(new_lines) + "\n")
    except Exception:
        pass


def _update_daily_portfolio():
    """每日刷新 walk-forward 组合持仓 (alphamax v8, 诚实管线)"""
    try:
        import subprocess

        py = DEFAULT_PYTHON
        script_path = (
            ROOT
            / "scripts"
            / "archive"
            / "alphamax"
            / "alphamax_v8_portfolio.py"
        )
        if not script_path.exists():
            script_path = ROOT / "scripts" / "alphamax_v8_portfolio.py"
        completed = subprocess.run(
            [py, str(script_path), "--live"],
            cwd=str(ROOT),
            capture_output=True,
            timeout=300,
            text=True,
        )
        if completed.returncode != 0:
            tail = (completed.stderr or completed.stdout or "").strip()[-400:]
            print(
                f"[portfolio] {script_path.name} exited "
                f"{completed.returncode}: {tail}",
                file=sys.stderr,
            )
    except Exception as exc:
        print(f"[portfolio] refresh failed: {exc}", file=sys.stderr)


def tick() -> int:
    _dump_errors_to_daily_log()
    _update_daily_portfolio()
    state = _load_state()
    pid = _active_pid(state)
    now = _now()

    if _paused(state, now):
        print("paused")
        return 0

    if _in_auto_window(now):
        if pid:
            print(f"running pid={pid}")
            return 0
        return start("auto")

    if pid and state.get("mode") == "auto":
        return stop(pause=False)

    if pid:
        print(f"running pid={pid}")
        return 0

    # Outside auto window, no process running, not paused: auto-restart manual run
    return start("manual")


def watch(interval_seconds: int) -> int:
    while True:
        try:
            tick()
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"watch error: {exc}", file=sys.stderr)
        time.sleep(max(5, interval_seconds))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="HermesAgent-compatible AIMiner auto runner"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    start_parser = subparsers.add_parser("start", help="Start a manual run now")
    start_parser.add_argument("manager_args", nargs=argparse.REMAINDER)

    resume_parser = subparsers.add_parser(
        "resume", help="Clear pause and start now"
    )
    resume_parser.add_argument("manager_args", nargs=argparse.REMAINDER)

    stop_parser = subparsers.add_parser("stop", help="Stop current run")
    stop_parser.add_argument("--no-pause", action="store_true")
    stop_parser.add_argument("--force", action="store_true")

    subparsers.add_parser("status", help="Print JSON status")
    subparsers.add_parser("tick", help="Run one schedule check")

    watch_parser = subparsers.add_parser(
        "watch", help="Run schedule loop forever"
    )
    watch_parser.add_argument("--interval-seconds", type=int, default=60)

    args = parser.parse_args()
    if args.command == "start":
        return start("manual", extra_args=args.manager_args or None)
    if args.command == "resume":
        return resume(extra_args=args.manager_args or None)
    if args.command == "stop":
        return stop(pause=not args.no_pause, force=args.force)
    if args.command == "status":
        return status()
    if args.command == "tick":
        return tick()
    if args.command == "watch":
        return watch(args.interval_seconds)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
