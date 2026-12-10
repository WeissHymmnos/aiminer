"""`/api/admin/reset` must never move data without an explicit token."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
import scripts.reset_workspace as reset_ws

from aiminer.api import app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Isolated workspace with one pool artifact to be reset."""
    results = tmp_path / "results"
    reports = results / "reports"
    reports.mkdir(parents=True)
    db = results / "alpha_miner.db"
    db.write_text("db", encoding="utf-8")
    report = reports / "factor.md"
    report.write_text("# report", encoding="utf-8")

    real_build = reset_ws.build_plan
    real_execute = reset_ws.execute_plan

    monkeypatch.setattr(
        reset_ws,
        "build_plan",
        lambda scopes, root=None: real_build(scopes, root=tmp_path),
    )
    monkeypatch.setattr(
        reset_ws,
        "execute_plan",
        lambda plan, confirm: real_execute(
            plan, confirm=confirm, root=tmp_path
        ),
    )
    monkeypatch.delenv("AIMINER_RESET_TOKEN", raising=False)
    return tmp_path, TestClient(app)


def _snapshot(root: Path) -> set[str]:
    return {
        str(path.relative_to(root))
        for path in root.rglob("*")
        if path.is_file()
    }


def test_reset_preview_does_not_move_anything(workspace):
    root, client = workspace
    before = _snapshot(root)

    response = client.post("/api/admin/reset", json={"scopes": ["pool"]})

    assert response.status_code == 200
    body = response.json()
    assert body["confirm"] is False
    assert _snapshot(root) == before


def test_reset_confirm_requires_configured_server_token(workspace):
    root, client = workspace
    before = _snapshot(root)

    response = client.post(
        "/api/admin/reset",
        json={"scopes": ["pool"], "confirm": True, "reset_token": "guess"},
    )

    assert response.status_code == 503
    assert _snapshot(root) == before


def test_reset_confirm_rejects_wrong_token(workspace, monkeypatch):
    root, client = workspace
    monkeypatch.setenv("AIMINER_RESET_TOKEN", "server-token")
    before = _snapshot(root)

    response = client.post(
        "/api/admin/reset",
        json={"scopes": ["pool"], "confirm": True, "reset_token": "nope"},
    )

    assert response.status_code == 403
    assert _snapshot(root) == before


def test_reset_confirm_with_blank_token_is_rejected(workspace, monkeypatch):
    root, client = workspace
    monkeypatch.setenv("AIMINER_RESET_TOKEN", "server-token")
    before = _snapshot(root)

    response = client.post(
        "/api/admin/reset",
        json={"scopes": ["pool"], "confirm": True},
    )

    assert response.status_code == 403
    assert _snapshot(root) == before


def test_reset_confirm_with_token_moves_into_trash(workspace, monkeypatch):
    root, client = workspace
    monkeypatch.setenv("AIMINER_RESET_TOKEN", "server-token")

    response = client.post(
        "/api/admin/reset",
        json={
            "scopes": ["pool"],
            "confirm": True,
            "reset_token": "server-token",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["confirm"] is True
    moved = body["moved"]
    assert any(item["path"] == "results/alpha_miner.db" for item in moved)
    # Originals are gone, recoverable copies live under results/.trash.
    assert not (root / "results" / "alpha_miner.db").exists()
    trashed = list((root / "results" / ".trash").rglob("alpha_miner.db"))
    assert trashed, "reset must move files into results/.trash, not delete them"


def test_reset_rejects_unknown_scope(workspace):
    root, client = workspace
    before = _snapshot(root)

    response = client.post("/api/admin/reset", json={"scopes": ["bogus"]})

    assert response.status_code == 400
    assert _snapshot(root) == before
