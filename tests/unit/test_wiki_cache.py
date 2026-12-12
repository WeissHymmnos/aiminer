"""Wiki page/graph parsing is cached and invalidated on vault changes."""

from __future__ import annotations

import pathlib

import pytest

from aiminer.routers import common as router_common

PAGE = """---
title: "{title}"
slug: "{slug}"
type: factor_card
status: failed
updated: "2026-01-01T00:00:00"
tags: [test]
related: [{related}]
---

Hypothesis body with a link to [[{link}]].
"""


def _write(vault: pathlib.Path, slug: str, *, title: str, related: str = "",
           link: str = "") -> pathlib.Path:
    path = vault / f"{slug}.md"
    path.write_text(
        PAGE.format(title=title, slug=slug, related=related, link=link),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def vault(tmp_path, monkeypatch):
    root = tmp_path / "wiki_vault"
    root.mkdir()
    _write(root, "page_a", title="Page A", related="page_b", link="page_b")
    _write(root, "page_b", title="Page B")
    monkeypatch.setattr(router_common, "WIKI_DIR", root)
    router_common._WIKI_CACHE.update(
        {"signature": None, "pages": {}, "graph": None}
    )
    return root


def test_second_load_is_served_from_cache(vault):
    first = router_common._load_wiki_pages()
    second = router_common._load_wiki_pages()

    assert set(first) == {"page_a", "page_b"}
    assert second is first, "unchanged vault should reuse the parsed pages"


def test_editing_page_content_invalidates_the_cache(vault):
    router_common._load_wiki_pages()

    _write(vault, "page_b", title="Page B edited")

    refreshed = router_common._load_wiki_pages()
    assert refreshed["page_b"]["title"] == "Page B edited"


def test_adding_a_page_invalidates_the_cache(vault):
    router_common._load_wiki_pages()

    _write(vault, "page_c", title="Page C")

    refreshed = router_common._load_wiki_pages()
    assert "page_c" in refreshed


def test_graph_cache_tracks_page_edits(vault):
    first = router_common._build_wiki_graph()
    assert {(e["source"], e["target"]) for e in first["edges"]} == {
        ("page_a", "page_b")
    }
    assert router_common._build_wiki_graph() is first

    # Drop the relation and re-point the wikilink at a new page.
    _write(vault, "page_a", title="Page A", link="page_c")
    _write(vault, "page_c", title="Page C")

    refreshed = router_common._build_wiki_graph()
    assert refreshed is not first
    pairs = {(e["source"], e["target"]) for e in refreshed["edges"]}
    assert pairs == {("page_a", "page_c")}


def test_missing_vault_returns_empty_mapping(tmp_path, monkeypatch):
    monkeypatch.setattr(router_common, "WIKI_DIR", tmp_path / "absent")
    router_common._WIKI_CACHE.update(
        {"signature": None, "pages": {}, "graph": None}
    )
    assert router_common._load_wiki_pages() == {}


def test_wiki_instance_is_reused_across_requests(vault, monkeypatch):
    """Lint/migrate must not rebuild LLMWiki (and rescan the vault) per call."""
    from aiminer.core.settings import build_settings
    from aiminer.core.wiki import LLMWiki
    from aiminer.routers import wiki as wiki_router

    tmp_root = vault.parent
    results = tmp_root / "results"
    results.mkdir(exist_ok=True)
    settings = build_settings(
        {
            "data_dir": str(tmp_root),
            "results_dir": str(results),
            "mode": "ricequant",
            "data_backend": "local",
            "local_data_path": str(tmp_root / "data"),
        }
    )
    monkeypatch.setattr(wiki_router, "SETTINGS", settings)
    monkeypatch.setattr(wiki_router, "_WIKI_INSTANCE", {"key": None, "wiki": None})

    created: list[LLMWiki] = []
    real_init = LLMWiki.__init__

    def _counting_init(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        created.append(self)

    monkeypatch.setattr(LLMWiki, "__init__", _counting_init)

    first = wiki_router._wiki_for_requests()
    second = wiki_router._wiki_for_requests()

    assert first is second
    assert len(created) == 1, "instance must be memoised across requests"


def test_scan_cache_is_reused_between_lint_calls(vault, monkeypatch):
    from aiminer.core.settings import build_settings
    from aiminer.core.wiki import LLMWiki

    tmp_root = vault.parent
    results = tmp_root / "results"
    results.mkdir(exist_ok=True)
    settings = build_settings(
        {
            "data_dir": str(tmp_root),
            "results_dir": str(results),
            "mode": "ricequant",
            "data_backend": "local",
            "local_data_path": str(tmp_root / "data"),
        }
    )
    wiki = LLMWiki(settings=settings)
    first = wiki._scan_vault()
    second = wiki._scan_vault()
    assert second is first, "parsed vault should be memoised on the instance"

    wiki._invalidate_vault_cache()
    assert wiki._scan_vault() is not first


def test_add_or_update_page_invalidates_the_scan_cache(tmp_path):
    """lint() after a write must see the new page, not a pre-write snapshot."""
    from aiminer.core.wiki import LLMWiki

    wiki = LLMWiki.__new__(LLMWiki)
    wiki.wiki_vault = str(tmp_path)
    wiki.index_file = str(tmp_path / "index.md")
    wiki.log_file = str(tmp_path / "log.md")
    wiki.disable_chroma = True
    wiki._batch_mode = False

    assert wiki._scan_vault() == {}

    wiki.add_or_update_page(
        slug="new_factor",
        title="New Factor",
        content="Body text.",
        metadata={"summary": "added after the cache was warmed"},
    )

    pages = wiki._scan_vault()
    assert "new_factor" in pages


def test_backlink_audit_keeps_concurrent_links(tmp_path):
    """Two pages linking the same target must both survive the RMW."""
    from aiminer.core.wiki import LLMWiki

    wiki = LLMWiki.__new__(LLMWiki)
    wiki.wiki_vault = str(tmp_path)
    wiki.index_file = str(tmp_path / "index.md")
    wiki.log_file = str(tmp_path / "log.md")
    wiki.disable_chroma = True
    wiki._batch_mode = False

    (tmp_path / "target.md").write_text(
        "---\ntitle: Target\n---\nbody\n", encoding="utf-8"
    )

    for slug in ("alpha_one", "alpha_two"):
        wiki.add_or_update_page(
            slug=slug,
            title=slug,
            content="card",
            metadata={"related": ["target"]},
        )

    text = (tmp_path / "target.md").read_text(encoding="utf-8")
    assert "[[alpha_one]]" in text
    assert "[[alpha_two]]" in text
    # The target body must still be intact (not replaced by a stale copy).
    assert "body" in text
    assert text.startswith("---")


def test_concurrent_backlinks_are_all_preserved(tmp_path):
    """8 threads appending to one target must not lose links (RMW lock)."""
    from concurrent.futures import ThreadPoolExecutor

    from aiminer.core.wiki import LLMWiki

    wiki = LLMWiki.__new__(LLMWiki)
    wiki.wiki_vault = str(tmp_path)
    wiki.index_file = str(tmp_path / "index.md")
    wiki.log_file = str(tmp_path / "log.md")
    wiki.disable_chroma = True
    wiki._batch_mode = True

    (tmp_path / "target.md").write_text(
        "---\ntitle: Target\n---\nshared body\n", encoding="utf-8"
    )

    def _write(index: int) -> None:
        wiki.add_or_update_page(
            slug=f"card_{index}",
            title=f"card {index}",
            content=f"card body {index}",
            metadata={"related": ["target"]},
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_write, range(8)))

    text = (tmp_path / "target.md").read_text(encoding="utf-8")
    for index in range(8):
        assert f"[[card_{index}]]" in text
    assert "shared body" in text
