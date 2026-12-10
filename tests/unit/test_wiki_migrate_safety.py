"""Wiki migration must never rewrite the vault without explicit confirmation."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from aiminer.api import app

LEGACY_PAGE = """# Legacy Factor Card

Hypothesis body that predates the enriched frontmatter schema.
Effectiveness: ❌ FAILED
"""


@pytest.fixture
def vault(tmp_path, monkeypatch):
    """Point the wiki at a throwaway vault and return (dir, client)."""
    vault_dir = tmp_path / "wiki_vault"
    vault_dir.mkdir()
    page = vault_dir / "legacy_card.md"
    page.write_text(LEGACY_PAGE, encoding="utf-8")
    results = tmp_path / "results"
    results.mkdir()

    from aiminer.core.settings import build_settings

    settings = build_settings(
        {
            "data_dir": str(tmp_path),
            "results_dir": str(results),
            "mode": "ricequant",
            "data_backend": "local",
            "local_data_path": str(tmp_path / "data"),
        }
    )
    # routers/wiki.py does `from common import *`, so it owns a copy of the
    # name: patch the module the endpoint actually reads.
    monkeypatch.setattr("aiminer.routers.wiki.SETTINGS", settings)
    return vault_dir, TestClient(app)


def _page(vault_dir: Path) -> str:
    """Content of the legacy page the migration would rewrite.

    ``LLMWiki`` bootstraps ``index.md``/``log.md`` on construction, so the
    assertion targets the page under migration rather than the whole dir.
    """
    return (vault_dir / "legacy_card.md").read_text(encoding="utf-8")


def test_migrate_dry_run_body_does_not_write(vault):
    vault_dir, client = vault
    before = _page(vault_dir)

    response = client.post("/api/wiki/migrate", json={"dry_run": True})

    assert response.status_code == 200
    body = response.json()
    assert body["dry_run"] is True
    assert body["upgraded"] == ["legacy_card"]
    assert _page(vault_dir) == before


def test_migrate_malformed_body_does_not_write(vault):
    """A JSON body that omits confirm must stay read-only."""
    vault_dir, client = vault
    before = _page(vault_dir)

    response = client.post("/api/wiki/migrate", json={"dry_run": False})

    assert response.status_code == 200
    assert response.json()["dry_run"] is True
    assert _page(vault_dir) == before


def test_migrate_unknown_body_field_is_rejected(vault):
    vault_dir, client = vault
    before = _page(vault_dir)

    response = client.post(
        "/api/wiki/migrate", json={"dry_run": False, "confirm": True, "x": 1}
    )

    assert response.status_code == 422
    assert _page(vault_dir) == before


def test_migrate_query_without_confirm_does_not_write(vault):
    vault_dir, client = vault
    before = _page(vault_dir)

    response = client.post("/api/wiki/migrate?dry_run=false")

    assert response.status_code == 200
    assert response.json()["dry_run"] is True
    assert _page(vault_dir) == before


def test_migrate_confirmed_write_rewrites_frontmatter(vault):
    vault_dir, client = vault

    response = client.post(
        "/api/wiki/migrate", json={"dry_run": False, "confirm": True}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["dry_run"] is False
    assert body["upgraded"] == ["legacy_card"]
    written = (vault_dir / "legacy_card.md").read_text(encoding="utf-8")
    assert written.startswith("---")
    assert 'slug: "legacy_card"' in written
    assert 'status: "failed"' in written
