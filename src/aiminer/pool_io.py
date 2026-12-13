"""Public load/persist helpers for alpha_pool. No SummaryAgent import."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
from typing import Any
import uuid

from loguru import logger
import numpy as np

from aiminer.core.constants import normalize_role_label


def _as_float(value: Any) -> Any:
    """Coerce numpy/pandas scalars to plain floats for SQLite.

    sqlite3 binds an `np.float32` through the buffer protocol, i.e. it stores
    a 4-byte BLOB instead of a number — the IC became unreadable and the JSON
    backup could not be encoded.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if np.isfinite(out) else None


def _as_int(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return None if value is None else int(value)
    if isinstance(value, int):
        return value
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _json_default(value: Any) -> Any:
    """Best-effort coercion for numpy/pandas scalars inside JSON payloads."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return str(value)


def _serialize_returns(returns: Any) -> dict[str, Any]:
    if returns is None or not hasattr(returns, "items"):
        return {}
    out: dict[str, Any] = {}
    for k, v in returns.items():
        try:
            key = k.isoformat() if hasattr(k, "isoformat") else str(k)
            out[key] = float(v)
        except (TypeError, ValueError):
            continue
    return out


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


# Single source of truth for the alpha_pool schema: (name, CREATE ddl,
# ALTER ddl). `timestamp` cannot be added via ALTER with a non-constant
# default, hence the separate ALTER type.
_ALPHA_POOL_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("id", "TEXT PRIMARY KEY", "TEXT"),
    ("role", "TEXT", "TEXT"),
    ("hypothesis", "TEXT", "TEXT"),
    ("code", "TEXT", "TEXT"),
    ("ic", "REAL", "REAL"),
    ("rank_ic", "REAL", "REAL"),
    ("report_path", "TEXT", "TEXT"),
    ("timestamp", "DATETIME DEFAULT CURRENT_TIMESTAMP", "DATETIME"),
    ("metrics_json", "TEXT", "TEXT"),
    ("returns_json", "TEXT", "TEXT"),
    ("is_effective", "INTEGER", "INTEGER"),
    ("perf_metric", "REAL", "REAL"),
    ("selection_score", "REAL", "REAL"),
    ("best_strategy_id", "TEXT", "TEXT"),
    ("best_strategy_metrics_json", "TEXT", "TEXT"),
    ("execution_style", "TEXT", "TEXT"),
    ("run_id", "TEXT", "TEXT"),
    ("agent_id", "TEXT", "TEXT"),
    ("iteration", "INTEGER", "INTEGER"),
    ("evaluation_mode", "TEXT", "TEXT"),
    ("evaluation_engine", "TEXT", "TEXT"),
    ("data_backend", "TEXT", "TEXT"),
    ("market_mode", "TEXT", "TEXT"),
    ("market_profile", "TEXT", "TEXT"),
    ("llm_provider", "TEXT", "TEXT"),
    ("llm_model", "TEXT", "TEXT"),
    ("is_simulated", "INTEGER", "INTEGER"),
    ("dsr", "REAL", "REAL"),
    ("n_trials", "INTEGER", "INTEGER"),
)

_CREATE_ALPHA_POOL = (
    "CREATE TABLE IF NOT EXISTS alpha_pool (\n"
    + ",\n".join(
        f"    {name} {create_ddl}"
        for name, create_ddl, _alter_ddl in _ALPHA_POOL_COLUMNS
    )
    + "\n)"
)


def ensure_alpha_pool_schema_conn(conn: sqlite3.Connection) -> None:
    """Create alpha_pool and add every canonical column that is missing.

    A database written by an older version can lack columns the INSERT names;
    sqlite then raised `OperationalError` and the whole run's factors were
    lost. The migration diffs `PRAGMA table_info` against the canonical list
    instead of maintaining a second hand-written ALTER list.
    """
    conn.execute(_CREATE_ALPHA_POOL)
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(alpha_pool)")
    }
    for name, _create_ddl, alter_ddl in _ALPHA_POOL_COLUMNS:
        if name in existing:
            continue
        try:
            conn.execute(
                f"ALTER TABLE alpha_pool ADD COLUMN {name} {alter_ddl}"
            )
        except sqlite3.OperationalError as exc:
            logger.warning(f"[Pool] could not add column {name}: {exc}")
    # Indexes must be created *after* the migration: a legacy table may not
    # have run_id/timestamp yet. Result listing orders by timestamp and
    # filters by run_id, and every creation path funnels through here.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_alpha_timestamp "
        "ON alpha_pool(timestamp)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_alpha_run_id ON alpha_pool(run_id)"
    )


def ensure_alpha_pool_schema(db_path: str | Path) -> None:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        ensure_alpha_pool_schema_conn(conn)


def load_alpha_pool_rows(
    db_path: str | Path, *, strict: bool = False
) -> list[dict[str, Any]]:
    path = Path(db_path)
    if not path.exists():
        return []
    ensure_alpha_pool_schema(path)
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT * FROM alpha_pool ORDER BY timestamp DESC"
            ).fetchall()
        except sqlite3.OperationalError as exc:
            if strict:
                raise
            logger.warning(f"[Pool] could not read alpha_pool: {exc}")
            return []
    records: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        for source, target in (
            ("metrics_json", "metrics"),
            ("returns_json", "returns"),
            ("best_strategy_metrics_json", "best_strategy_metrics"),
        ):
            raw = item.pop(source, None)
            try:
                item[target] = json.loads(raw) if raw else {}
            except Exception:
                item[target] = {}
        records.append(item)
    return records


def write_alpha_pool_json_backup(
    db_path: str | Path, results_path: str | Path
) -> None:
    output_path = Path(results_path) / "alpha_pool.json"
    try:
        # A failed read must never be written out as `[]`: that replaced a
        # good 150 MB backup with an empty file.
        records = load_alpha_pool_rows(db_path, strict=True)
    except sqlite3.Error as exc:
        logger.error(
            f"[Pool] alpha_pool.json backup skipped; read failed: {exc}"
        )
        return
    _atomic_write_json(output_path, records)


def persist_alpha_pool_rows(
    db_path: str | Path,
    results_path: str | Path,
    factors: list[dict[str, Any]],
    *,
    run_id: str | None = None,
) -> list[dict[str, Any]]:
    if not factors:
        return []
    db = Path(db_path)
    results = Path(results_path)
    results.mkdir(parents=True, exist_ok=True)
    ensure_alpha_pool_schema(db)
    reports = results / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    persisted: list[dict[str, Any]] = []
    with sqlite3.connect(db) as conn:
        cursor = conn.cursor()
        for factor in factors:
            factor = dict(factor)
            factor.pop("_normalized_return_series", None)
            # Never guess "crossover" from the prompt length: crossover
            # results already carry CROSSOVER_ROLE explicitly, and a long
            # legitimate role used to be mislabelled as 遗传交叉 here.
            factor["role"] = normalize_role_label(factor.get("role"))
            if not factor.get("id"):
                factor["id"] = f"alpha_{uuid.uuid4().hex[:8]}"
            report_path = factor.get("report_path")
            if not report_path:
                synth = reports / f"synthetic_{factor['id']}.md"
                if not synth.exists():
                    synth.write_text(
                        f"# {factor.get('hypothesis') or factor['id']}\n",
                        encoding="utf-8",
                    )
                report_path = str(synth)
                factor["report_path"] = report_path
            returns_dict = factor.get("returns") or {}
            metrics = factor.get("metrics") or {}
            cursor.execute(
                """
                INSERT OR REPLACE INTO alpha_pool
                    (id, role, hypothesis, code, ic, rank_ic, report_path,
                     metrics_json, returns_json, is_effective, perf_metric,
                     selection_score, best_strategy_id,
                     best_strategy_metrics_json, execution_style,
                     run_id, agent_id, iteration, evaluation_mode,
                     evaluation_engine, data_backend, market_mode,
                     market_profile, llm_provider, llm_model, is_simulated,
                     dsr, n_trials)
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    factor.get("id"),
                    factor.get("role"),
                    factor.get("hypothesis"),
                    factor.get("code"),
                    _as_float(
                        metrics.get(
                            "information_coefficient",
                            factor.get("perf_metric", 0.0),
                        )
                    ),
                    _as_float(metrics.get("rank_ic", 0.0)),
                    report_path,
                    json.dumps(
                        metrics, ensure_ascii=False, default=_json_default
                    ),
                    # Always coerce: a dict may still hold numpy scalars or
                    # Timestamp keys, and one TypeError rolled back the whole
                    # batch (losing every factor of the run).
                    json.dumps(
                        _serialize_returns(returns_dict),
                        ensure_ascii=False,
                        default=_json_default,
                    ),
                    int(bool(factor.get("is_effective"))),
                    _as_float(factor.get("perf_metric")),
                    _as_float(factor.get("selection_score")),
                    factor.get("best_strategy_id"),
                    json.dumps(
                        factor.get("best_strategy_metrics") or {},
                        ensure_ascii=False,
                        default=_json_default,
                    ),
                    factor.get("execution_style"),
                    factor.get("run_id", run_id),
                    factor.get("agent_id"),
                    _as_int(factor.get("iteration")),
                    factor.get("evaluation_mode"),
                    factor.get("evaluation_engine"),
                    factor.get("data_backend"),
                    factor.get("market_mode"),
                    factor.get("market_profile"),
                    factor.get("llm_provider"),
                    factor.get("llm_model"),
                    int(bool(factor.get("is_simulated", False))),
                    _as_float(factor.get("dsr")),
                    _as_int(factor.get("n_trials")),
                ),
            )
            persisted.append(factor)
            _notify_catalog("pool", factor)
        conn.commit()
    write_alpha_pool_json_backup(db, results)
    return persisted


def _notify_catalog(kind: str, payload: dict[str, Any]) -> None:
    if os.environ.get("FINAINCE_CATALOG", "1") == "0":
        return
    try:
        from finaince.catalog.hooks import accept_library_entry, accept_pool_row
    except ImportError:
        return
    if kind == "pool":
        accept_pool_row(payload)
    else:
        accept_library_entry(**payload)
