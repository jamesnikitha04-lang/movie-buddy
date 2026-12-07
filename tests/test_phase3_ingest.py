"""Tests for Phase 3 FastEmbed + ChromaDB ingestion and family thriller search."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from src.phase3_ingest import ingest_chunks_to_chroma, search_family_thriller


class _StubEmbedder:
    """Deterministic lightweight embedder for offline unit tests."""

    def embed(self, texts: list[str]):
        vectors = []
        for text in texts:
            lower = text.lower()
            vectors.append(
                [
                    1.0 if "thriller" in lower else 0.1,
                    1.0 if "family" in lower else 0.1,
                    1.0 if "mystery" in lower else 0.1,
                    0.5,
                ]
            )
        return vectors


class _InMemoryCollection:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def upsert(self, ids, documents, metadatas, embeddings) -> None:
        for i, d, m, e in zip(ids, documents, metadatas, embeddings):
            self.rows[i] = {"document": d, "metadata": m, "embedding": e}

    def count(self) -> int:
        return len(self.rows)

    def query(self, query_embeddings, n_results, include, where=None):
        q = query_embeddings[0]
        scored = []
        for tid, row in self.rows.items():
            vec = row["embedding"]
            dot = sum(a * b for a, b in zip(q, vec))
            norm_q = sum(a * a for a in q) ** 0.5
            norm_v = sum(a * a for a in vec) ** 0.5
            cos = dot / (norm_q * norm_v) if norm_q and norm_v else 0.0
            scored.append((1.0 - cos, tid, row))
        scored.sort(key=lambda x: x[0])
        top = scored[:n_results]
        return {
            "ids": [[x[1] for x in top]],
            "documents": [[x[2]["document"] for x in top]],
            "metadatas": [[x[2]["metadata"] for x in top]],
            "distances": [[x[0] for x in top]],
        }


class _InMemoryClient:
    def __init__(self) -> None:
        self.collections: dict[str, _InMemoryCollection] = {}

    def delete_collection(self, name: str) -> None:
        self.collections.pop(name, None)

    def get_or_create_collection(self, name: str, metadata=None):
        return self.collections.setdefault(name, _InMemoryCollection())

    def get_collection(self, name: str):
        return self.collections[name]


def test_ingest_and_family_thriller_filter_with_stub(tmp_path: Path) -> None:
    chunks_file = tmp_path / "chunks.jsonl"
    sample_chunks = [
        {
            "id": "m_1",
            "document": "Drishyam — Malayalam Movie. Genres: Drama, Thriller. Watch with: Family.",
            "metadata": {
                "title_id": "m_1",
                "title": "Drishyam",
                "type": "Movie",
                "release_year": 2013,
                "language": "Malayalam",
                "runtime_min": 160,
                "seasons": -1,
                "rating": 8.3,
                "certification_in": "U",
                "intensity": "Medium",
                "watch_with_pipe": "|Family|Friends|",
                "genres_pipe": "|Drama|Thriller|",
                "streaming_in_pipe": "|JioHotstar|",
                "free_to_watch": False,
                "where_to_watch_json": json.dumps([{"platform_group": "JioHotstar", "access_type": "paid_or_subscription", "checked_date": "2026-11-21"}]),
                "hook": "A father protects his family.",
                "tmdb_url": "https://www.themoviedb.org/movie/1",
            },
        },
        {
            "id": "m_2",
            "document": "Adult Horror Thriller — English Movie. Genres: Thriller, Horror.",
            "metadata": {
                "title_id": "m_2",
                "title": "Adult Horror Thriller",
                "type": "Movie",
                "release_year": 2024,
                "language": "English",
                "runtime_min": 105,
                "seasons": -1,
                "rating": 6.5,
                "certification_in": "A",
                "intensity": "Heavy",
                "watch_with_pipe": "|Friends|",
                "genres_pipe": "|Thriller|Horror|",
                "streaming_in_pipe": "|Netflix|",
                "free_to_watch": False,
                "where_to_watch_json": "[]",
                "hook": "Scary adult thriller.",
                "tmdb_url": "https://www.themoviedb.org/movie/2",
            },
        },
    ]
    chunks_file.write_text("\n".join(json.dumps(c) for c in sample_chunks), encoding="utf-8")

    client = _InMemoryClient()
    embedder = _StubEmbedder()
    summary = ingest_chunks_to_chroma(
        chunks_file,
        tmp_path / "chroma",
        embedder=embedder,
        client=client,
    )
    assert summary["indexed_count"] == 2

    results = search_family_thriller(tmp_path / "chroma", n_results=5, embedder=embedder, client=client)
    assert [r["title_id"] for r in results] == ["m_1"]


@pytest.mark.skipif(
    importlib.util.find_spec("fastembed") is None or importlib.util.find_spec("chromadb") is None,
    reason="fastembed and chromadb must be installed for live ChromaDB integration test",
)
def test_live_chroma_has_3000_titles_if_built() -> None:
    root = Path(__file__).resolve().parent.parent
    chroma_dir = root / "data" / "chroma"
    if not chroma_dir.exists():
        pytest.skip("Run scripts/run_phase3.py first to build data/chroma")
    import chromadb

    client = chromadb.PersistentClient(path=str(chroma_dir))
    col = client.get_collection("movie_buddy_titles")
    assert col.count() == 3000
