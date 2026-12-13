"""Headless TUI smoke test (Textual pilot): mount, populate tables, switch tabs."""

import sqlite3

import pytest

pytest.importorskip("textual")

from textual.widgets import DataTable  # noqa: E402


def _seed_db(db_path) -> None:
    from aiminer.core.strategy import ensure_strategy_table

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE alpha_pool (
                id TEXT PRIMARY KEY,
                hypothesis TEXT,
                ic REAL,
                is_effective INTEGER,
                timestamp TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO alpha_pool VALUES (?, ?, ?, ?, ?)",
            ("alpha_tui", "tui hypothesis", 0.042, 1, "2024-01-02"),
        )
    ensure_strategy_table(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO strategy_backtests (
                strategy_id, label, template_name, source_factor_id,
                is_primary, candidate_rank, selection_score,
                metrics_json, ran_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "strategy_tui",
                "TUI Strategy",
                "cs_top_bottom",
                "alpha_tui",
                1,
                0,
                0.5,
                '{"sharpe": 1.5, "max_drawdown": -0.2}',
                "2024-01-03",
            ),
        )
        conn.commit()


@pytest.mark.asyncio
async def test_tui_mounts_and_loads_tables(tmp_path, monkeypatch):
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    monkeypatch.setenv("AIMINER_RESULTS_DIR", str(results_dir))
    monkeypatch.setenv("AIMINER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AIMINER_API_BASE_URL", "http://127.0.0.1:9")
    _seed_db(results_dir / "alpha_miner.db")

    from aiminer.tui import TUIApp

    app = TUIApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        factors = app.query_one("#factors-table", DataTable)
        strategies = app.query_one("#strategies-table", DataTable)

        assert factors.row_count == 1
        assert strategies.row_count == 1
        # The factor's id is the row key used by the detail panel.
        assert "alpha_tui" in [key.value for key in factors.rows]
        assert "strategy_tui" in [key.value for key in strategies.rows]

        # Switching tabs must mount the other panes without raising.
        await pilot.press("ctrl+tab")
        await pilot.pause()
        await pilot.press("ctrl+tab")
        await pilot.pause()
