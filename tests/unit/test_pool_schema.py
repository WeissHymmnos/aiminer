"""alpha_pool schema migration must upgrade old databases in place."""

import sqlite3

from aiminer import pool_io


def _columns(db_path):
    with sqlite3.connect(db_path) as conn:
        return [row[1] for row in conn.execute("PRAGMA table_info(alpha_pool)")]


def test_legacy_table_is_upgraded_without_losing_rows(tmp_path):
    db = tmp_path / "legacy.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE alpha_pool ("
            "id TEXT PRIMARY KEY, code TEXT, ic REAL, timestamp TEXT)"
        )
        conn.execute(
            "INSERT INTO alpha_pool VALUES ('legacy', 'Rank($close)', 0.02,"
            " '2024-01-01')"
        )
        conn.commit()

    pool_io.ensure_alpha_pool_schema(db)

    columns = _columns(db)
    canonical = [name for name, _c, _a in pool_io._ALPHA_POOL_COLUMNS]
    assert set(canonical) <= set(columns)
    assert len(columns) == len(set(columns)), "duplicate columns"
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT id, code, ic FROM alpha_pool WHERE id='legacy'"
        ).fetchone()
    assert row == ("legacy", "Rank($close)", 0.02)


def test_persisting_into_a_legacy_database_succeeds(tmp_path):
    """The old failure mode: INSERT naming columns the table did not have."""
    db = tmp_path / "legacy_insert.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE alpha_pool (id TEXT PRIMARY KEY, code TEXT)")
        conn.commit()

    persisted = pool_io.persist_alpha_pool_rows(
        db,
        tmp_path / "results",
        [
            {
                "id": "alpha_legacy_insert",
                "code": "Rank($close)",
                "metrics": {"information_coefficient": 0.03},
                "returns": {"2024-01-01": 0.01},
            }
        ],
        run_id="run_legacy",
    )

    assert [row["id"] for row in persisted] == ["alpha_legacy_insert"]
    rows = pool_io.load_alpha_pool_rows(db)
    assert rows[0]["id"] == "alpha_legacy_insert"
    assert rows[0]["run_id"] == "run_legacy"


def test_schema_creation_is_idempotent(tmp_path):
    db = tmp_path / "fresh.db"
    pool_io.ensure_alpha_pool_schema(db)
    before = _columns(db)
    pool_io.ensure_alpha_pool_schema(db)

    assert _columns(db) == before


def test_fresh_schema_has_the_query_indexes(tmp_path):
    db = tmp_path / "indexed.db"
    pool_io.ensure_alpha_pool_schema(db)

    with sqlite3.connect(db) as conn:
        indexes = {
            row[1] for row in conn.execute("PRAGMA index_list(alpha_pool)")
        }
        plan = " ".join(
            row[3]
            for row in conn.execute(
                "EXPLAIN QUERY PLAN SELECT id FROM alpha_pool "
                "WHERE run_id='x'"
            )
        )

    assert {"idx_alpha_timestamp", "idx_alpha_run_id"} <= indexes
    assert "idx_alpha_run_id" in plan


def test_api_schema_ensure_upgrades_a_legacy_alpha_pool(tmp_path):
    """The router used to migrate only 7 of the 29 columns."""
    from aiminer import api as api_module

    db = tmp_path / "api_legacy.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE alpha_pool (id TEXT PRIMARY KEY)")
        api_module._ensure_db_schema(conn)
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(alpha_pool)")
        }
        indexes = {
            row[1] for row in conn.execute("PRAGMA index_list(alpha_pool)")
        }

    canonical = {name for name, _c, _a in pool_io._ALPHA_POOL_COLUMNS}
    assert canonical <= columns
    assert {"idx_alpha_timestamp", "idx_alpha_run_id"} <= indexes
