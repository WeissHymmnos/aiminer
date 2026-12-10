#!/usr/bin/env python3
"""Real-environment swarm run lifecycle smoke test.

The hermetic unit suite mocks the API in-process; this script exercises the
documented manual verification path from `verification_matrix.md`
(`runtime-api`, `frontend-run-control`) against a real uvicorn server:

    start -> status -> logs -> stop -> terminal status -> delete -> 404

It intentionally stops the run as soon as it reports `running`, so the smoke
finishes in seconds and does not depend on a full research iteration. Every
step prints PASS/FAIL and the script exits non-zero on the first failure.

Usage:
    PYTHONPATH=src python scripts/smoke_run_lifecycle.py
    PYTHONPATH=src python scripts/smoke_run_lifecycle.py --port 8123
    PYTHONPATH=src python scripts/smoke_run_lifecycle.py --keep-artifacts
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROLE = "smoke-lifecycle-verifier"


class SmokeFailure(RuntimeError):
    """Raised when a lifecycle assertion fails."""


def _log(step: str, message: str) -> None:
    print(f"[{step}] {message}", flush=True)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class ApiClient:
    def __init__(self, base_url: str, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict]:
        url = f"{self.base_url}{path}"
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(
            url, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, _parse(body)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            return exc.code, _parse(body)

    def wait_ready(self, timeout: float) -> None:
        deadline = time.time() + timeout
        last_error: str | None = None
        while time.time() < deadline:
            try:
                status, body = self.request("GET", "/api/health", timeout=5)
                if status == 200:
                    _log("health", f"ready {body.get('status', 'ok')}")
                    return
                last_error = f"HTTP {status}: {body}"
            except (urllib.error.URLError, OSError) as exc:
                last_error = str(exc)
            time.sleep(0.25)
        raise SmokeFailure(f"API did not become ready: {last_error}")


def resolve_llm_target(
    provider: str | None, model: str | None
) -> dict:
    """Resolve the LLM target the way the application itself would."""
    try:
        sys.path.insert(0, str(REPO_ROOT / "src"))
        from aiminer.core.settings import build_settings

        settings = build_settings({"mode": "ricequant", "data_backend": "local"})
        resolved = {
            "llm_provider": provider or settings.llm_provider,
            "llm_model": model or settings.llm_model,
            "llm_reasoning_effort": settings.llm_reasoning_effort,
        }
    except Exception as exc:  # pragma: no cover - defensive for smoke runs
        _log("start", f"settings resolution fell back to environment: {exc}")
        resolved = {
            "llm_provider": provider or os.getenv("AIMINER_LLM_PROVIDER"),
            "llm_model": model or os.getenv("AIMINER_LLM_MODEL"),
            "llm_reasoning_effort": os.getenv("AIMINER_LLM_REASONING_EFFORT"),
        }
    return {k: v for k, v in resolved.items() if v}


def _parse(body: str) -> dict:
    if not body:
        return {}
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return {"raw": body[:2000]}
    return parsed if isinstance(parsed, dict) else {"data": parsed}


def start_server(port: int, env: dict, log_file: Path) -> subprocess.Popen:
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "aiminer.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]
    handle = log_file.open("wb")
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=handle,
        stderr=subprocess.STDOUT,
    )
    proc._smoke_log_handle = handle  # keep the handle alive until shutdown
    return proc


def stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


def wait_for_status(
    client: ApiClient,
    run_id: str,
    wanted: set[str],
    timeout: float,
    poll: float = 0.3,
) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        status, body = client.request("GET", f"/api/swarm/runs/{run_id}")
        if status != 200:
            raise SmokeFailure(f"status lookup failed: HTTP {status} {body}")
        last = body
        current = str(body.get("status"))
        if current in wanted:
            return body
        if current in {"failed", "completed"} and "failed" not in wanted:
            raise SmokeFailure(
                f"run reached terminal status {current!r} before "
                f"{sorted(wanted)}: {json.dumps(body)[:400]}"
            )
        time.sleep(poll)
    raise SmokeFailure(
        f"run {run_id} never reached {sorted(wanted)}; last={json.dumps(last)[:400]}"
    )


def assert_logs_grow(client: ApiClient, run_id: str, timeout: float) -> int:
    """The log endpoint must expose the terminal status event."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, body = client.request(
            "GET", f"/api/swarm/runs/{run_id}/logs?offset=0&limit=500"
        )
        if status != 200:
            raise SmokeFailure(f"logs lookup failed: HTTP {status} {body}")
        entries = body.get("items") or body.get("entries") or []
        for entry in entries:
            if isinstance(entry, dict) and entry.get("event") == "stopped":
                _log("logs", f"terminal stopped event observed ({len(entries)} entries)")
                return len(entries)
        time.sleep(0.3)
    raise SmokeFailure("the log stream never reported a terminal 'stopped' event")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument(
        "--startup-timeout", type=float, default=60.0, help="API boot timeout"
    )
    parser.add_argument(
        "--stop-timeout",
        type=float,
        default=90.0,
        help="Max seconds to wait for the run to reach 'stopped'",
    )
    parser.add_argument(
        "--iterations", type=int, default=1, help="Swarm iterations for the run"
    )
    parser.add_argument(
        "--role", default=DEFAULT_ROLE, help="Role assigned to the smoke run"
    )
    parser.add_argument(
        "--local-data-path",
        default=os.getenv("AIMINER_LOCAL_DATA_PATH", ""),
        help="Local parquet/CSV dataset used by the smoke run",
    )
    parser.add_argument(
        "--llm-provider",
        default=None,
        help="Override the provider resolved from settings/.env",
    )
    parser.add_argument(
        "--llm-model",
        default=None,
        help="Override the model resolved from settings/.env",
    )
    parser.add_argument(
        "--pin-llm-fields",
        action="store_true",
        help="Send llm_provider/model in the payload instead of relying on "
        "server-side resolution",
    )
    parser.add_argument(
        "--keep-artifacts",
        action="store_true",
        help="Keep the run manifest/log even when the delete step fails",
    )
    args = parser.parse_args(argv)

    port = args.port or free_port()
    base_url = f"http://{args.host}:{port}"
    env = os.environ.copy()
    env.setdefault("PYTHONPATH", str(REPO_ROOT / "src"))
    env.setdefault("AIMINER_DISABLE_CHROMA", "1")
    env.setdefault("MPLBACKEND", "Agg")
    token = env.get("AIMINER_AUTH_TOKEN")
    client = ApiClient(base_url, token=token)

    log_file = Path(tempfile_dir()) / f"aiminer-smoke-{port}.log"
    server = start_server(port, env, log_file)
    run_id: str | None = None
    try:
        client.wait_ready(args.startup_timeout)

        _log("start", "POST /api/swarm/runs")
        target = resolve_llm_target(args.llm_provider, args.llm_model)
        _log(
            "start",
            f"server resolves llm={target['llm_provider']}/"
            f"{target['llm_model']} effort={target['llm_reasoning_effort']}",
        )
        config = {
            "iterations": args.iterations,
            "mode": "ricequant",
            "data_backend": "local",
            "engine": "pandas",
            "roles": [args.role],
            "parallel": False,
            "market_profile": env.get("AIMINER_MARKET_PROFILE", "futures"),
            "local_data_path": args.local_data_path or None,
            "client_run_key": f"smoke-{port}-{int(time.time())}",
        }
        if args.pin_llm_fields:
            # Exercise the explicit-override path (what the Web form sends
            # when the operator fills the provider fields in).
            config.update(target)
            _log("start", "pinning llm fields in the request payload")
        status, body = client.request("POST", "/api/swarm/runs", config)
        if status != 200:
            raise SmokeFailure(f"start failed: HTTP {status} {body}")
        run_id = str(body.get("run_id"))
        _log("start", f"run_id={run_id} status={body.get('status')}")

        _log("status", "waiting for 'running'")
        running = wait_for_status(client, run_id, {"running"}, timeout=60.0)
        _log("status", f"status={running.get('status')} pid={running.get('process_pid')}")

        _log("logs", "reading log stream")
        status, logs = client.request(
            "GET", f"/api/swarm/runs/{run_id}/logs?offset=0&limit=50"
        )
        if status != 200:
            raise SmokeFailure(f"logs failed: HTTP {status} {logs}")
        entry_count = int(logs.get("total") or 0) or len(
            logs.get("items") or logs.get("entries") or []
        )
        _log("logs", f"received {entry_count} entries")
        if entry_count == 0:
            raise SmokeFailure("the run produced no log entries")

        _log("stop", "POST /api/swarm/runs/{run_id}/stop")
        status, body = client.request("POST", f"/api/swarm/runs/{run_id}/stop")
        if status != 200:
            raise SmokeFailure(f"stop failed: HTTP {status} {body}")
        _log("stop", f"status={body.get('status')}")

        stopped = wait_for_status(
            client, run_id, {"stopped"}, timeout=args.stop_timeout
        )
        if stopped.get("ended_at") in (None, ""):
            raise SmokeFailure("stopped run is missing ended_at")
        _log("stop", f"status={stopped.get('status')} ended_at={stopped.get('ended_at')}")

        assert_logs_grow(client, run_id, timeout=30.0)

        _log("delete", "DELETE /api/swarm/runs/{run_id}")
        status, body = client.request("DELETE", f"/api/swarm/runs/{run_id}")
        if status != 200:
            raise SmokeFailure(f"delete failed: HTTP {status} {body}")
        status, body = client.request("GET", f"/api/swarm/runs/{run_id}")
        if status != 404:
            raise SmokeFailure(
                f"deleted run is still visible: HTTP {status} {body}"
            )
        _log("delete", "run manifest removed (404 as expected)")
        run_id = None
        print("\nSMOKE PASS: start -> logs -> stop -> delete lifecycle verified")
        return 0
    except SmokeFailure as exc:
        print(f"\nSMOKE FAIL: {exc}")
        if run_id and not args.keep_artifacts:
            print(f"run artifacts kept for inspection: {run_id}")
        return 1
    finally:
        stop_server(server)
        handle = getattr(server, "_smoke_log_handle", None)
        if handle is not None:
            handle.close()
        if server.returncode not in (0, -15, None):
            print(f"uvicorn exited with {server.returncode}; log: {log_file}")
            tail = log_file.read_text(errors="replace").strip().splitlines()[-20:]
            if tail:
                print("\n".join(tail))


def tempfile_dir() -> str:
    import tempfile

    return tempfile.mkdtemp(prefix="aiminer-smoke-")


if __name__ == "__main__":
    sys.exit(main())
