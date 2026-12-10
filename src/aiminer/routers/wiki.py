"""Quant knowledge graph, wiki pages, and documentation APIRouter."""

from __future__ import annotations

import os
from pathlib import Path
import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict

from aiminer.routers.common import *

router = APIRouter(tags=["wiki"])
wiki_router = router


@wiki_router.get("/api/wiki/index")
def wiki_index(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=LIST_PAGE_LIMIT_DEFAULT, ge=1),
) -> Dict[str, Any]:
    pages = _load_wiki_pages()
    rows = [
        {
            "slug": slug,
            "title": page["title"],
            "updated": page["updated"],
            "type": page["type"],
            "status": page["status"],
        }
        for slug, page in pages.items()
    ]
    rows.sort(key=lambda item: item.get("updated") or "", reverse=True)
    total = len(rows)
    start = max(0, offset)
    page_limit = _list_limit(limit, LIST_PAGE_LIMIT_MAX)
    end = min(total, start + page_limit)
    return {
        "items": rows[start:end],
        "total": total,
        "offset": start,
        "limit": page_limit,
        "next_offset": end,
    }


@wiki_router.get("/api/wiki/page/{slug}", response_class=PlainTextResponse)
def wiki_page(slug: str) -> PlainTextResponse:
    slug = _safe_segment(slug)
    path = WIKI_DIR / f"{slug}.md"
    if not path.exists() or path.name in {"index.md", "log.md"}:
        raise HTTPException(404, "wiki page not found")
    return PlainTextResponse(
        path.read_text(encoding="utf-8"),
        media_type="text/markdown; charset=utf-8",
    )


@wiki_router.get("/api/wiki/graph")
def wiki_graph() -> Dict[str, Any]:
    return _build_wiki_graph()


_WIKI_INSTANCE: Dict[str, Any] = {"key": None, "wiki": None}
_WIKI_INSTANCE_LOCK = threading.Lock()


def _wiki_for_requests():
    """Reuse one LLMWiki instance across HTTP requests.

    Building it reloads the embedding backend and (before `_scan_vault`) the
    whole vault; lint/migrate are read-heavy so the instance is memoised and
    only rebuilt when the vault signature changes.
    """
    from aiminer.core.wiki import LLMWiki

    # Key on the vault the *settings* point at (not the module-level default):
    # tests and multi-workspace deployments swap SETTINGS, and a stale instance
    # would write into the wrong directory.
    vault_dir = Path(getattr(SETTINGS, "wiki_dir", None) or WIKI_DIR)
    # `_wiki_vault_signature` uses one `scandir` pass (~45 ms for 20k pages);
    # a `glob` + two `stat` calls per file costs ~1 s and dominated lint.
    signature = _wiki_vault_signature(vault_dir)
    if signature is not None:
        signature = (str(vault_dir), signature)

    with _WIKI_INSTANCE_LOCK:
        cached = _WIKI_INSTANCE["wiki"]
        if (
            cached is not None
            and signature is not None
            and _WIKI_INSTANCE["key"] == signature
        ):
            # Signature already covers content changes (name/size/mtime), so a
            # changed vault produces a new instance with a cold cache; do NOT
            # invalidate here or every request pays a full re-scan.
            return cached
        wiki = LLMWiki(settings=SETTINGS)
        _WIKI_INSTANCE["wiki"] = wiki
        _WIKI_INSTANCE["key"] = signature
        return wiki


@wiki_router.post("/api/wiki/lint")
def wiki_lint(
    stale_days: int = 30,
    actor: Actor = Depends(_require_actor),
) -> Dict[str, Any]:
    _audit(actor, "wiki.lint", "wiki", {"stale_days": stale_days})
    try:
        wiki = _wiki_for_requests()
        return wiki.lint(stale_days=stale_days)
    except Exception as exc:
        raise HTTPException(500, f"lint failed: {exc}")


@wiki_router.put("/api/wiki/page/{slug}")
def wiki_update_page(
    slug: str,
    req: WikiPageUpdateRequest,
    actor: Actor = Depends(_require_actor),
) -> Dict[str, Any]:
    slug = _safe_segment(slug)
    path = WIKI_DIR / f"{slug}.md"
    if path.name in {"index.md", "log.md"}:
        raise HTTPException(400, "system wiki pages are read-only")
    if not path.exists():
        raise HTTPException(404, "wiki page not found")
    meta, _body = parse_wiki_frontmatter(req.content)
    frontmatter_slug = str(meta.get("slug") or "").strip()
    if frontmatter_slug and _safe_segment(frontmatter_slug) != slug:
        raise HTTPException(400, "frontmatter slug must match requested slug")
    _audit(actor, "wiki.update", slug)
    normalized = req.content.rstrip() + "\n"
    path.write_text(normalized, encoding="utf-8")
    return {
        "status": "saved",
        "slug": slug,
        "bytes": len(normalized.encode("utf-8")),
    }


class WikiMigrateRequest(BaseModel):
    """Migration request.

    The vault rewrite is destructive, so writes require an explicit
    ``confirm=True``: a malformed request (JSON body sent to a query-param
    endpoint, wrong content type, typo in a client) must never modify user
    notes. ``dry_run`` therefore defaults to True and ``confirm`` gates the
    write path.
    """

    model_config = ConfigDict(extra="forbid")

    dry_run: bool = True
    confirm: bool = False


@wiki_router.post("/api/wiki/migrate")
def wiki_migrate(
    request: Optional[WikiMigrateRequest] = None,
    dry_run: Optional[bool] = Query(default=None),
    confirm: Optional[bool] = Query(default=None),
    actor: Actor = Depends(_require_actor),
) -> Dict[str, Any]:
    from aiminer.core.wiki import LLMWiki

    requested_write = False
    if request is not None:
        requested_write = request.dry_run is False and bool(request.confirm)
    if dry_run is False and confirm:
        requested_write = True
    effective_dry_run = not requested_write
    _audit(
        actor,
        "wiki.migrate",
        "wiki",
        {
            "dry_run": effective_dry_run,
            "requested_write": not effective_dry_run,
        },
    )
    try:
        wiki = _wiki_for_requests()
        result = wiki.migrate_legacy_pages(dry_run=effective_dry_run)
    except Exception as exc:
        raise HTTPException(500, f"migrate failed: {exc}")
    if not effective_dry_run:
        with _WIKI_INSTANCE_LOCK:
            _WIKI_INSTANCE["wiki"] = None
            _WIKI_INSTANCE["key"] = None
    result["dry_run"] = effective_dry_run
    if effective_dry_run and not result.get("confirm_error"):
        result["hint"] = (
            "dry-run: no files were written. Send {\"dry_run\": false, "
            "\"confirm\": true} to apply the migration."
        )
    return result


# Backward compatibility aliases
wiki_page_detail = wiki_page
