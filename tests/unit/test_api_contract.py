import asyncio
from datetime import datetime, timedelta
import importlib
import json
import os
import sqlite3
import threading

from fastapi import HTTPException
from pydantic import ValidationError
import pytest

from aiminer.core.strategy import persist_strategy_result

os.environ["AIMINER_DISABLE_AUTH"] = "true"

import aiminer.api as api  # noqa: E402


def _module():
    return importlib.reload(api)


def _prepare_db(tmp_path):
    results_dir = tmp_path / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    return results_dir / "alpha_miner.db"


class _AliveProcess:
    def __init__(self, pid: int):
        self.pid = pid
        self.join_calls = []

    def is_alive(self) -> bool:
        return True

    def join(self, timeout=None) -> None:
        self.join_calls.append(timeout)


class _ExitedProcess:
    def __init__(self, exitcode: int = 0):
        self.exitcode = exitcode
        self.pid = 0

    def join(self) -> None:
        return None


class _QueueStub:
    def __init__(self):
        self.items = []

    def put(self, payload, timeout=None):
        self.items.append((payload, timeout))


class _PsutilProcessStub:
    def __init__(
        self, pid: int, create_time: float = 1234.0, status: str = "sleeping"
    ):
        self.pid = pid
        self._create_time = create_time
        self._status = status

    def is_running(self) -> bool:
        return True

    def status(self) -> str:
        return self._status

    def create_time(self) -> float:
        return self._create_time


def test_results_endpoint_returns_paginated_shape():
    mod = _module()
    payload = mod.get_results(run_id=None, offset=0, limit=10)
    assert {"items", "total", "offset", "limit", "next_offset"} <= set(
        payload.keys()
    )
    assert payload["limit"] == 10
    if payload["items"]:
        assert {"selection_score", "best_strategy_id"} <= set(
            payload["items"][0].keys()
        )


def test_results_endpoint_legacy_alpha_pool_schema(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db_path = _prepare_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE alpha_pool (
                id TEXT PRIMARY KEY,
                role TEXT,
                hypothesis TEXT,
                code TEXT,
                ic REAL,
                rank_ic REAL,
                is_effective INTEGER,
                perf_metric REAL,
                report_path TEXT,
                timestamp TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO alpha_pool (
                id, role, hypothesis, code, ic, rank_ic, is_effective, perf_metric, report_path, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "alpha_legacy",
                "researcher",
                "legacy hypothesis",
                "rank(close)",
                0.11,
                0.07,
                1,
                1.5,
                "legacy.md",
                "2024-01-01T00:00:00",
            ),
        )
        conn.commit()

    mod = _module()
    payload = mod.get_results(run_id=None, offset=0, limit=10)

    assert payload["items"][0]["id"] == "alpha_legacy"
    assert "selection_score" in payload["items"][0]
    assert payload["items"][0]["selection_score"] is None
    assert payload["items"][0]["best_strategy_id"] is None


def test_factor_crossover_endpoint_uses_selected_pool_factors(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    db_path = _prepare_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE alpha_pool (
                id TEXT PRIMARY KEY,
                role TEXT,
                hypothesis TEXT,
                code TEXT,
                ic REAL,
                rank_ic REAL,
                metrics_json TEXT,
                returns_json TEXT,
                perf_metric REAL,
                is_simulated INTEGER,
                timestamp TEXT,
                data_backend TEXT,
                evaluation_mode TEXT,
                evaluation_engine TEXT,
                market_profile TEXT,
                market_mode TEXT
            )
            """
        )
        for factor_id, ic in (("alpha_a", 0.03), ("alpha_b", 0.02)):
            conn.execute(
                """
                INSERT INTO alpha_pool (
                    id, role, hypothesis, code, ic, rank_ic, metrics_json,
                    returns_json, perf_metric, is_simulated, timestamp,
                    data_backend, evaluation_mode, evaluation_engine,
                    market_profile, market_mode
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    factor_id,
                    "role",
                    f"hypothesis {factor_id}",
                    "Rank($close)",
                    ic,
                    ic / 2,
                    json.dumps(
                        {"information_coefficient": ic, "rank_ic": ic / 2}
                    ),
                    json.dumps({"2024-01-01": ic}),
                    ic,
                    0,
                    "2024-01-01T00:00:00",
                    "ricequant",
                    "ricequant",
                    "polars",
                    "cn_stock",
                    "single",
                ),
            )
        conn.commit()

    mod = _module()
    calls = {}

    class _DummyManager:
        def __init__(self, roles=None, **kwargs):
            calls["init"] = kwargs
            self.alpha_pool = []

        def run_genetic_crossover(self, **kwargs):
            calls["run"] = kwargs
            return {
                "status": "accepted",
                "reason": "accepted",
                "parent_factor_ids": [
                    factor["id"] for factor in kwargs["parent_factors"]
                ],
                "factor": {
                    "id": "alpha_hybrid",
                    "hypothesis": "hybrid",
                    "code": "Rank($close)",
                    "perf_metric": 0.02,
                    "metrics": {"information_coefficient": 0.02},
                    "returns": {},
                },
            }

    monkeypatch.setattr(mod, "PortfolioManager", _DummyManager)

    payload = asyncio.run(
        mod.run_factor_crossover(
            mod.FactorCrossoverRequest(
                factor_ids=["alpha_a", "alpha_b"],
                crossover_iterations=2,
            ),
            actor=mod.Actor(identity="test"),
        )
    )

    assert payload["status"] == "accepted"
    assert payload["parent_factor_ids"] == ["alpha_a", "alpha_b"]
    assert calls["init"]["crossover_iterations"] == 2
    assert calls["run"]["iterations"] == 2
    assert calls["run"]["agent_id"] == "agent_crossover_pool"
    assert [factor["id"] for factor in calls["run"]["parent_factors"]] == [
        "alpha_a",
        "alpha_b",
    ]


def test_wiki_index_returns_paginated_shape():
    mod = _module()
    payload = mod.wiki_index(offset=0, limit=10)
    assert {"items", "total", "offset", "limit", "next_offset"} <= set(
        payload.keys()
    )
    assert payload["limit"] == 10


def test_wiki_graph_returns_nodes_and_edges():
    mod = _module()
    payload = mod.wiki_graph()
    assert "nodes" in payload
    assert "edges" in payload


def test_swarm_status_available_when_auth_disabled():
    mod = _module()
    actor = mod.Actor(identity="auth-disabled")
    payload = mod.swarm_status(actor=actor)
    assert "running_count" in payload


def test_missing_auth_token_defaults_to_auth_disabled(monkeypatch):
    monkeypatch.delenv("AIMINER_DISABLE_AUTH", raising=False)
    monkeypatch.delenv("AIMINER_AUTH_TOKEN", raising=False)

    mod = _module()
    actor = mod._require_actor(credentials=None, request=None)

    assert actor.identity == "auth-disabled"
    assert mod.AUTH_DISABLED is True


def test_disconnected_remote_maps_to_service_unavailable():
    mod = _module()
    exc = RuntimeError("Disconnected from the remote server")

    http_exc = mod._service_error(exc, "backtest failed")

    assert http_exc.status_code == 503
    assert "RiceQuant disconnected" in http_exc.detail


def test_swarm_logs_tail_returns_recent_entries(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_dir = tmp_path / "results" / "swarm_runs"
    run_dir.mkdir(parents=True)
    (run_dir / "run_1.json").write_text("{}", encoding="utf-8")
    (run_dir / "run_1.jsonl").write_text(
        "\n".join(
            json.dumps(
                {"message": f"log-{index}", "timestamp": f"00:00:0{index}"}
            )
            for index in range(5)
        ),
        encoding="utf-8",
    )

    mod = _module()
    actor = mod.Actor(identity="auth-disabled")
    payload = mod.get_swarm_run_logs(
        "run_1", offset=0, limit=2, tail=True, actor=actor
    )

    assert [item["message"] for item in payload["items"]] == ["log-3", "log-4"]
    assert payload["offset"] == 3
    assert payload["next_offset"] == 5


def test_swarm_logs_tail_ignores_corrupt_recent_lines(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_dir = tmp_path / "results" / "swarm_runs"
    run_dir.mkdir(parents=True)
    (run_dir / "run_2.json").write_text("{}", encoding="utf-8")
    (run_dir / "run_2.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"message": "log-0", "timestamp": "00:00:00"}),
                json.dumps({"message": "log-1", "timestamp": "00:00:01"}),
                json.dumps({"message": "log-2", "timestamp": "00:00:02"}),
                "{broken-json",
                json.dumps({"message": "log-4", "timestamp": "00:00:04"}),
            ]
        ),
        encoding="utf-8",
    )

    mod = _module()
    actor = mod.Actor(identity="auth-disabled")
    payload = mod.get_swarm_run_logs(
        "run_2", offset=0, limit=2, tail=True, actor=actor
    )

    assert [item["message"] for item in payload["items"]] == ["log-4"]
    assert payload["offset"] == 3
    assert payload["next_offset"] == 5


def test_stop_swarm_marks_run_stopping_while_process_is_alive(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_stop_live"
    mod._write_run_manifest(
        run_id,
        {
            "status": "running",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 4321,
        },
    )
    run_state = mod.RunState(
        run_id=run_id,
        process=_AliveProcess(pid=4321),
        queue=_QueueStub(),
        listener_thread=None,
        config={},
    )
    with mod.state.lock:
        mod.state.runs[run_id] = run_state
    stopped_pids = []
    monkeypatch.setattr(
        mod, "_stop_process_tree", lambda pid: stopped_pids.append(pid)
    )

    actor = mod.Actor(identity="auth-disabled")
    response = mod.stop_swarm(run_id, actor=actor)
    detail = mod.get_swarm_run(run_id, actor=actor)
    manifest = mod._load_json(mod._manifest_path(run_id))

    assert response["status"] == "stopping"
    assert stopped_pids == [4321]
    assert manifest["status"] == "stopping"
    assert manifest.get("ended_at") is None
    assert detail["status"] == "stopping"
    assert detail["is_active"] is True


def test_wait_run_process_finalizes_stop_requested_run_as_stopped(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_stop_exit"
    mod._write_run_manifest(
        run_id,
        {
            "status": "stopping",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 9876,
        },
    )

    mod._wait_run_process(run_id, _ExitedProcess(exitcode=0), _QueueStub())

    actor = mod.Actor(identity="auth-disabled")
    detail = mod.get_swarm_run(run_id, actor=actor)
    logs = mod.get_swarm_run_logs(
        run_id, offset=0, limit=10, tail=False, actor=actor
    )

    assert detail["status"] == "stopped"
    assert detail["is_active"] is False
    assert detail["ended_at"] is not None
    assert any(item.get("status") == "stopped" for item in logs["items"])


def test_shutdown_event_stops_active_swarm_process(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_shutdown_live"
    mod._write_run_manifest(
        run_id,
        {
            "status": "running",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 2468,
        },
    )
    process = _AliveProcess(pid=2468)
    run_state = mod.RunState(
        run_id=run_id,
        process=process,
        queue=_QueueStub(),
        listener_thread=None,
        config={},
    )
    with mod.state.lock:
        mod.state.runs[run_id] = run_state
    stopped_pids = []
    monkeypatch.setattr(
        mod, "_stop_process_tree", lambda pid: stopped_pids.append(pid)
    )

    mod._shutdown_active_swarm_runs()
    detail = mod._load_json(mod._manifest_path(run_id))

    assert stopped_pids == [2468]
    assert process.join_calls == [5]
    assert detail["status"] == "stopped"
    assert detail["ended_at"] is not None
    assert run_id not in mod.state.runs


def test_stale_starting_run_is_recovered(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AIMINER_STALE_STARTING_SECONDS", "1")
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_stale_starting"
    stale_time = (datetime.utcnow() - timedelta(seconds=10)).isoformat(
        timespec="seconds"
    )
    mod._write_run_manifest(
        run_id,
        {
            "status": "starting",
            "created_at": stale_time,
            "started_at": stale_time,
        },
    )

    actor = mod.Actor(identity="auth-disabled")
    detail = mod.get_swarm_run(run_id, actor=actor)

    assert detail["status"] == "failed"
    assert detail["is_active"] is False
    assert detail["ended_at"] is not None
    assert "stale starting run" in detail["failure_reason"]


def test_delete_run_blocks_manifest_active_process_after_api_restart(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_restart_active"
    create_time = 4321.0
    mod._write_run_manifest(
        run_id,
        {
            "status": "running",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 24680,
            "process_create_time": create_time,
        },
    )
    mod._log_path(run_id).write_text(
        '{"message":"still running"}\n', encoding="utf-8"
    )
    monkeypatch.setattr(
        mod.psutil,
        "Process",
        lambda pid: _PsutilProcessStub(pid, create_time=create_time),
    )

    actor = mod.Actor(identity="auth-disabled")
    with pytest.raises(HTTPException) as exc_info:
        mod.delete_swarm_run(run_id, actor=actor)

    assert exc_info.value.status_code == 409
    assert mod._manifest_path(run_id).exists()
    assert mod._log_path(run_id).exists()


def test_swarm_status_counts_manifest_active_process_after_api_restart(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    create_time = 111.0
    mod._write_run_manifest(
        "run_manifest_active",
        {
            "status": "running",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 13579,
            "process_create_time": create_time,
        },
    )
    monkeypatch.setattr(
        mod.psutil,
        "Process",
        lambda pid: _PsutilProcessStub(pid, create_time=create_time),
    )

    payload = mod.swarm_status(actor=mod.Actor(identity="auth-disabled"))

    assert payload["running_count"] == 1
    assert payload["active_run_ids"] == ["run_manifest_active"]


def test_running_filter_excludes_inactive_running_manifest(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_inactive_running"
    mod._write_run_manifest(
        run_id,
        {
            "status": "running",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 999999,
            "process_create_time": 10.0,
        },
    )

    def _missing_process(pid):
        raise mod.psutil.NoSuchProcess(pid)

    monkeypatch.setattr(mod.psutil, "Process", _missing_process)
    actor = mod.Actor(identity="auth-disabled")

    running = mod.list_swarm_runs(
        status_filter="running", offset=0, limit=10, actor=actor
    )
    all_runs = mod.list_swarm_runs(
        status_filter=None, offset=0, limit=10, actor=actor
    )

    assert running["items"] == []
    assert all_runs["items"][0]["run_id"] == run_id
    assert all_runs["items"][0]["status"] == "stopped"
    assert all_runs["items"][0]["is_active"] is False


def test_run_manifest_writes_are_atomic_and_run_locked(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_manifest_lock"
    mod._write_run_manifest(run_id, {"status": "starting"})

    threads = [
        threading.Thread(
            target=mod._write_run_manifest,
            args=(run_id, {f"key_{index}": index}),
        )
        for index in range(12)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    manifest = mod._load_json(mod._manifest_path(run_id))

    assert manifest["status"] == "starting"
    for index in range(12):
        assert manifest[f"key_{index}"] == index


def test_swarm_config_rejects_invalid_enum_before_route_creates_run(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    mod = _module()

    with pytest.raises(ValidationError):
        mod.SwarmConfig.model_validate(
            {
                "iterations": 1,
                "mode": "ricequant",
                "data_backend": "not-a-backend",
                "engine": "polars",
                "roles": ["researcher"],
            }
        )

    assert not mod.SWARM_RUN_DIR.exists() or not list(
        mod.SWARM_RUN_DIR.glob("run_*.json")
    )


def test_runtime_request_models_normalize_compatible_aliases():
    mod = _module()

    config = mod.SwarmConfig.model_validate(
        {
            "iterations": 1,
            "evaluation_mode": "rq",
            "data_backend": "csv",
            "evaluation_engine": "pl",
            "roles": "researcher",
            "market_mode": "multi",
            "market_profile": "cn",
            "market_profiles": "cn,us",
            "local_data_path": "/tmp/data",
            "local_data_layout": "contracts",
        }
    )

    assert config.mode == "ricequant"
    assert config.data_backend == "local"
    assert config.engine == "polars"
    assert config.roles == ["researcher"]
    assert config.market_mode == "batch"
    assert config.market_profile == "cn_stock"
    assert config.market_profiles == ["cn_stock", "us_stock"]
    assert config.local_data_layout == "instrument_files"


def test_swarm_config_accepts_codex_llm_provider():
    mod = _module()

    config = mod.SwarmConfig.model_validate(
        {
            "iterations": 1,
            "roles": ["researcher"],
            "llm_provider": "codex",
            "llm_model": "gpt-5.4",
            "llm_reasoning_effort": "XHIGH",
            "embedding_provider": "local",
        }
    )

    assert config.llm_provider == "codex"
    assert config.llm_model == "gpt-5.4"
    assert config.llm_reasoning_effort == "xhigh"
    assert config.embedding_provider == "local"


def test_start_swarm_reuses_existing_client_run_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod._write_run_manifest(
        "run_existing",
        {
            "run_id": "run_existing",
            "status": "running",
            "config": {"client_run_key": "retry_1"},
        },
    )

    response = mod.start_swarm(
        mod.SwarmConfig.model_validate(
            {
                "iterations": 1,
                "roles": ["researcher"],
                "client_run_key": "retry_1",
            }
        ),
        actor=mod.Actor(identity="test"),
    )

    assert response == {"status": "existing", "run_id": "run_existing"}


def test_swarm_config_rejects_codex_embedding_provider():
    mod = _module()

    with pytest.raises(ValueError):
        mod.SwarmConfig.model_validate(
            {
                "iterations": 1,
                "roles": ["researcher"],
                "llm_provider": "codex",
                "embedding_provider": "codex",
            }
        )


def test_swarm_config_rejects_invalid_reasoning_effort():
    mod = _module()

    with pytest.raises(ValueError):
        mod.SwarmConfig.model_validate(
            {
                "iterations": 1,
                "roles": ["researcher"],
                "llm_provider": "codex",
                "llm_reasoning_effort": "extreme",
            }
        )


def test_delete_strategy_handles_missing_strategy_table(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db_path = _prepare_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE unrelated (id TEXT PRIMARY KEY)")
        conn.commit()

    mod = _module()
    actor = mod.Actor(identity="auth-disabled")

    with pytest.raises(HTTPException) as exc_info:
        mod.delete_strategy("strategy_missing", actor=actor)

    assert exc_info.value.status_code == 404

    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert "strategy_backtests" in tables


def test_frontend_fallback_uses_frontend_dist_build_output(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    frontend_dist = tmp_path / "frontend" / "dist"
    frontend_dist.mkdir(parents=True)
    html = "<!doctype html><html><body>frontend ok</body></html>"
    (frontend_dist / "index.html").write_text(html, encoding="utf-8")

    mod = _module()
    response = mod.frontend_fallback("wiki")

    assert response.body.decode("utf-8") == html


def test_strategy_endpoints_surface_template_name_and_rationale(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    persist_strategy_result(
        tmp_path / "results" / "alpha_miner.db",
        {
            "strategy_id": "strategy_seed_1",
            "label": "Seed Strategy",
            "template_name": "cs_top_bottom",
            "rationale": "Agent prefers cross-sectional long-short execution.",
            "run_type": "strategy_backtest",
            "expression": "rank(delta(close, 5))",
            "strategy_config": {
                "label": "Seed Strategy",
                "strategy_mode": "cross_sectional",
                "signal_source": "expression",
                "direction": "long_short",
                "selection_rule": "top_bottom_n",
            },
            "metrics": {"sharpe": 1.23},
            "daily_returns": {"2024-01-01": 0.01},
            "positions": {},
            "trade_stats": {},
            "chart_paths": {},
            "market": "cn_stock",
            "engine": "polars",
            "ran_at": "2024-01-01T00:00:00",
            "run_id": "run_seed_1",
            "source_factor_id": "alpha_1",
            "candidate_rank": 1,
            "selection_score": 0.42,
            "is_primary": True,
            "market_profile": "cn_stock",
            "data_backend": "local",
        },
    )

    mod = _module()
    listing = mod.get_strategies(run_id=None, offset=0, limit=10)
    detail = mod.get_strategy("strategy_seed_1")

    assert listing["items"][0]["template_name"] == "cs_top_bottom"
    assert (
        listing["items"][0]["rationale"]
        == "Agent prefers cross-sectional long-short execution."
    )
    assert detail["template_name"] == "cs_top_bottom"
    assert (
        detail["rationale"]
        == "Agent prefers cross-sectional long-short execution."
    )


def test_strategy_endpoints_support_legacy_schema(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db_path = _prepare_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE strategy_backtests (
                strategy_id TEXT PRIMARY KEY,
                label TEXT,
                run_type TEXT,
                strategy_mode TEXT,
                signal_source TEXT,
                expression_json TEXT,
                strategy_config_json TEXT,
                metrics_json TEXT,
                daily_returns_json TEXT,
                positions_json TEXT,
                trade_stats_json TEXT,
                chart_paths_json TEXT,
                market TEXT,
                engine TEXT,
                ran_at TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO strategy_backtests (
                strategy_id, label, run_type, strategy_mode, signal_source,
                expression_json, strategy_config_json, metrics_json,
                daily_returns_json, positions_json, trade_stats_json,
                chart_paths_json, market, engine, ran_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "strategy_legacy",
                "Legacy Strategy",
                "strategy_backtest",
                "cross_sectional",
                "expression",
                json.dumps({"expression": "rank(close)"}),
                json.dumps({"label": "Legacy Strategy"}),
                json.dumps({"sharpe": 1.0}),
                json.dumps({"2024-01-01": 0.01}),
                json.dumps({}),
                json.dumps({}),
                json.dumps({}),
                "cn_stock",
                "polars",
                "2024-01-01T00:00:00",
            ),
        )
        conn.commit()

    mod = _module()
    listing = mod.get_strategies(run_id=None, offset=0, limit=10)
    detail = mod.get_strategy("strategy_legacy")

    assert listing["items"][0]["strategy_id"] == "strategy_legacy"
    assert listing["items"][0]["template_name"] is None
    assert listing["items"][0]["selection_score"] is None
    assert detail["strategy_id"] == "strategy_legacy"
    assert detail.get("template_name") is None
    assert detail["expression"] == "rank(close)"


def test_startup_event_migrates_alpha_and_strategy_tables(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    db_path = _prepare_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE alpha_pool (
                id TEXT PRIMARY KEY,
                role TEXT,
                hypothesis TEXT,
                code TEXT,
                ic REAL,
                rank_ic REAL,
                is_effective INTEGER,
                perf_metric REAL,
                report_path TEXT,
                timestamp TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE strategy_backtests (
                strategy_id TEXT PRIMARY KEY,
                label TEXT,
                run_type TEXT,
                strategy_mode TEXT,
                signal_source TEXT,
                expression_json TEXT,
                strategy_config_json TEXT,
                metrics_json TEXT,
                daily_returns_json TEXT,
                positions_json TEXT,
                trade_stats_json TEXT,
                chart_paths_json TEXT,
                market TEXT,
                engine TEXT,
                ran_at TEXT
            )
            """
        )
        conn.commit()

    mod = _module()
    asyncio.run(mod.startup_event())

    with sqlite3.connect(db_path) as conn:
        alpha_columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(alpha_pool)").fetchall()
        }
        strategy_columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(strategy_backtests)"
            ).fetchall()
        }

    assert {
        "selection_score",
        "best_strategy_id",
        "execution_style",
    } <= alpha_columns
    assert {
        "template_name",
        "rationale",
        "run_id",
        "selection_score",
    } <= strategy_columns


def test_swarm_config_does_not_hardcode_llm_provider():
    """Omitting the LLM fields must defer to the server's settings/.env."""
    mod = _module()

    config = mod.SwarmConfig.model_validate({"roles": ["researcher"]})

    assert config.llm_provider is None
    assert config.llm_model is None
    assert config.llm_base_url is None


def test_swarm_config_treats_blank_llm_fields_as_server_default():
    mod = _module()

    config = mod.SwarmConfig.model_validate(
        {
            "roles": ["researcher"],
            "llm_provider": "   ",
            "llm_model": "",
            "embedding_provider": " ",
        }
    )

    assert config.llm_provider is None
    assert config.llm_model is None
    assert config.embedding_provider is None


def test_swarm_config_accepts_opencode_go_provider():
    mod = _module()

    config = mod.SwarmConfig.model_validate(
        {
            "roles": ["researcher"],
            "llm_provider": "OpenCode-Go",
            "llm_model": "deepseek-v4.1-flash",
            "llm_reasoning_effort": "HIGH",
        }
    )

    assert config.llm_provider == "opencode-go"
    assert config.llm_reasoning_effort == "high"


def test_swarm_config_exposes_parallel_executor_choice():
    """The API must accept the executor knob the manager already supports."""
    mod = _module()

    assert mod.SwarmConfig.model_validate({"roles": ["r"]}).swarm_executor is None
    for raw, expected in (
        ("thread", "thread"),
        ("threads", "thread"),
        ("PROCESS", "process"),
        ("multi-process", "process"),
        ("  ", None),
        (None, None),
    ):
        config = mod.SwarmConfig.model_validate(
            {"roles": ["r"], "swarm_executor": raw}
        )
        assert config.swarm_executor == expected

    with pytest.raises(ValidationError):
        mod.SwarmConfig.model_validate(
            {"roles": ["r"], "swarm_executor": "gpu"}
        )


def test_wait_run_process_marks_signal_kill_as_failed(tmp_path, monkeypatch):
    """A worker killed by a signal is a failure, not an operator stop."""
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = "run_signal_kill"
    mod._write_run_manifest(
        run_id,
        {
            "status": "running",
            "started_at": "2024-01-01T00:00:00",
            "process_pid": 1234,
        },
    )

    mod._wait_run_process(run_id, _ExitedProcess(exitcode=-9), _QueueStub())

    manifest = mod._load_json(mod._manifest_path(run_id))
    assert manifest["status"] == "failed"
    assert manifest["failure_reason"] == "worker killed by signal 9"


def test_write_run_manifest_without_fcntl(tmp_path, monkeypatch):
    """Windows has no fcntl; the manifest writer must still work."""
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(mod, "fcntl", None)

    manifest = mod._write_run_manifest(
        "run_no_fcntl", {"status": "running", "started_at": "2024-01-01"}
    )

    assert manifest["status"] == "running"
    assert mod._load_json(mod._manifest_path("run_no_fcntl"))["status"] == "running"


def test_results_endpoint_paginates_in_sql(tmp_path, monkeypatch):
    """Total comes from COUNT(*), and offset/limit are applied by SQLite."""
    monkeypatch.chdir(tmp_path)
    db_path = _prepare_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE alpha_pool (id TEXT PRIMARY KEY, perf_metric REAL,"
            " timestamp TEXT)"
        )
        for idx in range(5):
            conn.execute(
                "INSERT INTO alpha_pool (id, perf_metric, timestamp)"
                " VALUES (?, ?, ?)",
                (f"f{idx}", 0.1 - idx * 0.01, f"2024-01-0{idx + 1}"),
            )
        conn.commit()

    mod = _module()
    page = mod.get_results(run_id=None, offset=1, limit=2)

    assert page["total"] == 5
    assert [row["id"] for row in page["items"]] == ["f3", "f2"]
    assert page["offset"] == 1
    assert page["limit"] == 2
    assert page["next_offset"] == 3


def test_crossover_endpoint_times_out(monkeypatch):
    import time

    mod = _module()
    import aiminer.routers.backtest as backtest_mod

    def _slow(*_args, **_kwargs):
        time.sleep(0.3)
        return {"status": "accepted"}

    monkeypatch.setattr(backtest_mod, "_run_factor_crossover_sync", _slow)
    monkeypatch.setattr(backtest_mod, "CROSSOVER_TIMEOUT_SECONDS", 0.01)

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(
            mod.run_factor_crossover(
                mod.FactorCrossoverRequest(
                    factor_ids=[], crossover_iterations=1
                ),
                actor=mod.Actor(identity="test"),
            )
        )

    assert excinfo.value.status_code == 504


def test_swarm_config_bounds_iterations_and_roles():
    """Unbounded iterations/roles let one POST queue an enormous swarm."""
    mod = _module()
    base = {
        "mode": "ricequant",
        "data_backend": "ricequant",
        "engine": "polars",
    }
    with pytest.raises(ValidationError):
        mod.SwarmConfig.model_validate(
            {**base, "iterations": 5000, "roles": ["r"]}
        )
    with pytest.raises(ValidationError):
        mod.SwarmConfig.model_validate(
            {**base, "iterations": 1, "roles": ["r"] * 64}
        )
    with pytest.raises(ValidationError):
        mod.SwarmConfig.model_validate(
            {**base, "iterations": 1, "roles": []}
        )
    ok = mod.SwarmConfig.model_validate(
        {**base, "iterations": 3, "roles": ["role_a", "role_b"]}
    )
    assert ok.iterations == 3


def test_listen_run_queue_survives_a_bad_record(tmp_path, monkeypatch):
    """One OSError must not kill the listener and lose the terminal event."""
    monkeypatch.chdir(tmp_path)
    mod = _module()
    mod.SWARM_RUN_DIR.mkdir(parents=True, exist_ok=True)
    emitted = []

    class _Queue:
        def __init__(self):
            self.items = [
                {"type": "log", "message": "boom", "level": "INFO"},
                {"type": "log", "message": "after", "level": "INFO"},
                None,
            ]

        def get(self, timeout=None):
            return self.items.pop(0)

    real_append = mod._append_jsonl
    calls = {"n": 0}

    def _append(path, record):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk hiccup")
        real_append(path, record)

    monkeypatch.setattr(mod, "_append_jsonl", _append)
    monkeypatch.setattr(mod, "_emit_event", emitted.append)

    mod._listen_run_queue("run_bad_record", _Queue())

    assert [record.get("message") for record in emitted] == ["after"]


def test_start_swarm_terminates_worker_when_registration_fails(
    tmp_path, monkeypatch
):
    """An unregistered worker must be killed, not left mining unattended."""
    monkeypatch.chdir(tmp_path)
    mod = _module()

    class _FakeProcess:
        pid = 999999

        def __init__(self, *args, **kwargs):
            self.terminated = False
            self.joined = False

        def start(self):
            return None

        def terminate(self):
            self.terminated = True

        def join(self, timeout=None):
            self.joined = True

        def is_alive(self):
            return False

    created = {}

    def _factory(*args, **kwargs):
        proc = _FakeProcess()
        created["process"] = proc
        return proc

    monkeypatch.setattr(mod.multiprocessing, "Process", _factory)

    def _boom(*args, **kwargs):
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(mod, "_register_run", _boom)

    with pytest.raises(RuntimeError, match="registry unavailable"):
        mod.start_swarm(
            mod.SwarmConfig.model_validate(
                {"iterations": 1, "roles": ["researcher"]}
            ),
            actor=mod.Actor(identity="test"),
        )

    assert created["process"].terminated is True
    assert created["process"].joined is True


def test_count_rows_rejects_unsafe_identifiers():
    """`_count_rows` interpolates identifiers; never accept caller input."""
    mod = _module()

    assert mod._count_rows("alpha_pool; DROP TABLE x", "run_id", "r") == 0
    assert mod._count_rows("alpha_pool", "run_id) OR 1=1 --", "r") == 0
