"""Idempotent ingest: repeat = no-op, changed text = re-index; front matter; CLI. DB and models mocked."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from apps.documents import ingest_service as svc  # noqa: E402
from rag import ingest  # noqa: E402


class FakeDb:
    """In-memory stand-in for the documents table, chunk store and embeddings."""

    def __init__(self, monkeypatch):
        self.docs: dict[str, SimpleNamespace] = {}
        self.vectors: dict[str, int] = {}
        self.fail_embeddings = False
        monkeypatch.setattr(svc, "get_document", lambda kb, doc_id: self.docs.get(doc_id))
        monkeypatch.setattr(
            svc,
            "get_documents_by_external_id",
            lambda ext, knowledge_base_ids=None: [d for d in self.docs.values() if d.external_id == ext],
        )
        monkeypatch.setattr(svc, "create_document_record", self.create)
        monkeypatch.setattr(svc, "update_document_for_reingest", lambda doc_id, source, meta: None)
        monkeypatch.setattr(svc, "set_document_status", self.set_status)
        monkeypatch.setattr(svc, "finish_document", self.finish)
        monkeypatch.setattr(
            svc,
            "build_chunks",
            lambda text, doc_id, kb, ext, source: [f"{doc_id}:{i}" for i in range(len(text) // 50 + 1)],
        )
        monkeypatch.setattr(svc, "delete_document_vectors", lambda doc_id: self.vectors.pop(doc_id, None))
        monkeypatch.setattr(svc, "add_chunks", self.add_chunks)

    def create(self, kb, external_id, source, meta):
        doc = SimpleNamespace(
            doc_id=f"d{len(self.docs) + 1}",
            external_id=external_id,
            status="pending",
            chunks_count=0,
            content_hash=None,
        )
        self.docs[doc.doc_id] = doc
        return doc

    def set_status(self, doc_id, status, error=None):
        self.docs[doc_id].status = status

    def finish(self, doc_id, chunks_count, content_hash):
        self.docs[doc_id].status, self.docs[doc_id].chunks_count = "done", chunks_count
        self.docs[doc_id].content_hash = content_hash

    def add_chunks(self, chunks):
        if self.fail_embeddings:
            raise RuntimeError("embedding model unavailable")
        self.vectors[chunks[0].split(":")[0]] = len(chunks)


def test_header_and_hash():
    meta = {"title": "Політика", "version": "2", "updated": "2025-06-15", "source": "policy_v2.md"}
    assert svc.build_header(meta) == "Політика (v2, оновлено 2025-06-15) — policy_v2.md"
    assert svc.build_header({}) == ""
    assert svc.build_indexed_text("тіло", {}) == "тіло"
    assert svc.content_hash("a") != svc.content_hash("b")


def test_repeat_is_noop_and_changed_text_reindexes(monkeypatch):
    db = FakeDb(monkeypatch)
    first = svc.ingest_document("kb", "a.md", "text one", {"title": "A"})
    again = svc.ingest_document("kb", "a.md", "text one", {"title": "A"})
    changed = svc.ingest_document("kb", "a.md", "text two", {"title": "A"})
    new_version = svc.ingest_document("kb", "a.md", "text two", {"title": "A", "version": "2"})

    assert (first.unchanged, again.unchanged, changed.unchanged, new_version.unchanged) == (False, True, False, False)
    assert len(db.docs) == 1 and first.doc_id == again.doc_id == changed.doc_id


def test_failure_flags_document_failed_and_retry_reindexes(monkeypatch):
    db = FakeDb(monkeypatch)
    db.fail_embeddings = True
    with pytest.raises(RuntimeError):
        svc.ingest_document("kb", "a.md", "text", {})
    assert db.docs["d1"].status == "failed"

    db.fail_embeddings = False
    assert svc.ingest_document("kb", "a.md", "text", {}).unchanged is False
    assert db.docs["d1"].status == "done"


def test_empty_text_and_unknown_doc_id_are_rejected(monkeypatch):
    FakeDb(monkeypatch)
    with pytest.raises(ValueError):
        svc.ingest_document("kb", "a.md", "  ", {})
    with pytest.raises(LookupError):
        svc.ingest_document("kb", None, "text", {}, doc_id="missing")


def test_front_matter():
    raw = '---\ntitle: "Return policy"\nversion: 2\nupdated: 2025-06-15\n---\n\n# H\nbody'
    fields, text = ingest.parse_front_matter(raw)
    assert fields == {"title": "Return policy", "version": "2", "updated": "2025-06-15"}
    assert text == "# H\nbody"
    assert ingest.parse_front_matter("# no front matter") == ({}, "# no front matter")
    assert ingest.parse_front_matter("---\nunclosed") == ({}, "---\nunclosed")


def test_cli_is_idempotent_over_a_directory(tmp_path, monkeypatch):
    db = FakeDb(monkeypatch)
    monkeypatch.setattr(ingest, "ensure_knowledge_base", lambda name: "kb")
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.md").write_text("---\ntitle: A\nversion: 1\n---\nалфа", encoding="utf-8")
    (tmp_path / "sub" / "b.txt").write_text("# Бета\nтекст", encoding="utf-8")
    (tmp_path / "skip.pdf").write_text("x", encoding="utf-8")

    assert ingest.main([str(tmp_path), "--knowledge-base", "t"]) == 0
    assert sorted(d.external_id for d in db.docs.values()) == ["a.md", "sub/b.txt"]
    stamps = {d.doc_id: d.content_hash for d in db.docs.values()}

    assert ingest.main([str(tmp_path), "--task-name", "t"]) == 0
    assert {d.doc_id: d.content_hash for d in db.docs.values()} == stamps

    (tmp_path / "a.md").write_text("---\ntitle: A\nversion: 2\n---\nалфа", encoding="utf-8")
    ingest.main([str(tmp_path), "--knowledge-base", "t"])
    assert db.docs["d1"].content_hash != stamps["d1"] and db.docs["d2"].content_hash == stamps["d2"]


def test_cli_exit_codes(tmp_path, monkeypatch):
    db = FakeDb(monkeypatch)
    monkeypatch.setattr(ingest, "ensure_knowledge_base", lambda name: "kb")
    assert ingest.main([str(tmp_path / "nope"), "--knowledge-base", "t"]) == 2
    assert ingest.main([str(tmp_path), "--knowledge-base", "t"]) == 2
    (tmp_path / "a.md").write_text("текст", encoding="utf-8")
    db.fail_embeddings = True
    assert ingest.main([str(tmp_path), "--knowledge-base", "t"]) == 1
