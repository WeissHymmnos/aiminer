"""Knowledge-base completeness marker: a half-finished build must self-heal."""

import json
import os

from aiminer.core.rag import RAGModule


class _FakeCollection:
    def __init__(self, items=None):
        self.items = list(items or [])
        self.add_calls = 0

    def count(self):
        return len(self.items)

    def add(self, documents, metadatas, ids):
        self.add_calls += 1
        self.items.extend(ids)


class _FakeClient:
    def __init__(self):
        self.deleted = []
        self.collections = {}

    def delete_collection(self, name):
        self.deleted.append(name)
        self.collections.pop(name, None)

    def get_or_create_collection(self, name, embedding_function=None):
        return self.collections.setdefault(name, _FakeCollection())


def _module(tmp_path, existing=0):
    rag = RAGModule.__new__(RAGModule)
    rag.db_dir = str(tmp_path / "chroma" / "tag")
    os.makedirs(rag.db_dir, exist_ok=True)
    rag.docs_dir = str(tmp_path / "docs")
    os.makedirs(rag.docs_dir, exist_ok=True)
    rag.rebuild = False
    rag.embedding_fn = None
    rag.client = _FakeClient()
    rag.knowledge_col = _FakeCollection([f"id{i}" for i in range(existing)])
    rag.client.collections["knowledge_base"] = rag.knowledge_col
    return rag


def _marker(rag):
    path = os.path.join(rag.db_dir, ".knowledge_base.json")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def test_legacy_store_is_adopted_without_rebuilding(tmp_path):
    rag = _module(tmp_path, existing=874)

    rag._init_knowledge_base()

    assert rag.client.deleted == []
    assert _marker(rag)["expected"] == 874


def test_truncated_store_is_rebuilt(tmp_path):
    rag = _module(tmp_path, existing=3)
    rag._write_kb_marker(10)
    (tmp_path / "docs" / "note.md").write_text(
        "# Title\n\nSome research knowledge.\n", encoding="utf-8"
    )

    rag._init_knowledge_base()

    assert rag.client.deleted == ["knowledge_base"]
    rebuilt = rag.client.collections["knowledge_base"]
    assert rebuilt.add_calls >= 1
    marker = _marker(rag)
    assert marker["expected"] == rebuilt.count()
    assert marker["expected"] >= 1
    # A second start sees a complete store and does nothing.
    rag.client.deleted.clear()
    rag._init_knowledge_base()
    assert rag.client.deleted == []


def test_failed_build_does_not_mark_the_store_complete(tmp_path):
    rag = _module(tmp_path, existing=0)
    (tmp_path / "docs" / "note.md").write_text(
        "# Title\n\nbody\n", encoding="utf-8"
    )

    def _boom(**kwargs):
        raise RuntimeError("embedding backend down")

    rag.knowledge_col.add = _boom  # type: ignore[method-assign]

    rag._init_knowledge_base()

    assert _marker(rag) is None
    assert rag.knowledge_col.count() == 0
