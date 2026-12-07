"""Phase 3: Embed Phase 2 chunks with FastEmbed (BGE-small ONNX) and persist in ChromaDB."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable


MODEL_NAME = "BAAI/bge-small-en-v1.5"
COLLECTION_NAME = "movie_buddy_titles"
DEFAULT_BATCH_SIZE = 64


def load_chunks(chunks_jsonl_path: Path) -> list[dict[str, Any]]:
    """Load Phase 2 chunks from JSONL, failing fast if missing or empty."""
    if not chunks_jsonl_path.is_file() or chunks_jsonl_path.stat().st_size == 0:
        raise ValueError(f"Chunks file missing or empty: {chunks_jsonl_path}")

    chunks: list[dict[str, Any]] = []
    with chunks_jsonl_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                chunks.append(json.loads(line))
    if not chunks:
        raise ValueError(f"No chunks found in {chunks_jsonl_path}")
    return chunks


def _batched(items: list[dict[str, Any]], batch_size: int) -> Iterable[list[dict[str, Any]]]:
    """Yield consecutive slices of size batch_size."""
    for start in range(0, len(items), batch_size):
        yield items[start : start + batch_size]


def create_embedder(model_name: str = MODEL_NAME):
    """Instantiate CPU-only FastEmbed TextEmbedding model (no PyTorch, no API key)."""
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=model_name)


def ingest_chunks_to_chroma(
    chunks_jsonl_path: Path,
    chroma_dir: Path,
    *,
    collection_name: str = COLLECTION_NAME,
    model_name: str = MODEL_NAME,
    batch_size: int = DEFAULT_BATCH_SIZE,
    reset_collection: bool = True,
    embedder: Any | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Embed every chunk with FastEmbed BGE-small and persist to ChromaDB under chroma_dir."""
    chunks = load_chunks(chunks_jsonl_path)
    if embedder is None:
        embedder = create_embedder(model_name=model_name)

    if client is None:
        import chromadb

        chroma_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_dir))

    if reset_collection:
        try:
            client.delete_collection(name=collection_name)
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine", "embedding_model": model_name},
    )

    total_upserted = 0
    for batch in _batched(chunks, batch_size):
        ids = [item["id"] for item in batch]
        documents = [item["document"] for item in batch]
        metadatas = [item["metadata"] for item in batch]
        vectors = [list(map(float, vec)) for vec in embedder.embed(documents)]
        collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
            embeddings=vectors,
        )
        total_upserted += len(batch)

    return {
        "chunks_source": str(chunks_jsonl_path),
        "chroma_dir": str(chroma_dir),
        "collection_name": collection_name,
        "embedding_model": model_name,
        "indexed_count": collection.count(),
        "upserted_batches_total": total_upserted,
    }


def search_chroma(
    query: str,
    chroma_dir: Path,
    *,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
    collection_name: str = COLLECTION_NAME,
    model_name: str = MODEL_NAME,
    embedder: Any | None = None,
    client: Any | None = None,
) -> list[dict[str, Any]]:
    """Query persisted ChromaDB using a FastEmbed query vector and optional metadata filter."""
    if not query.strip():
        return []
    if embedder is None:
        embedder = create_embedder(model_name=model_name)
    if client is None:
        import chromadb

        client = chromadb.PersistentClient(path=str(chroma_dir))

    collection = client.get_collection(name=collection_name)
    query_vec = [float(x) for x in next(iter(embedder.embed([query])))]

    query_kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        query_kwargs["where"] = where

    raw = collection.query(**query_kwargs)
    ids = (raw.get("ids") or [[]])[0]
    docs = (raw.get("documents") or [[]])[0]
    metas = (raw.get("metadatas") or [[]])[0]
    dists = (raw.get("distances") or [[]])[0]

    results: list[dict[str, Any]] = []
    for title_id, doc, meta, dist in zip(ids, docs, metas, dists):
        results.append(
            {
                "title_id": title_id,
                "score": round(1.0 - float(dist), 4),
                "title": meta.get("title"),
                "type": meta.get("type"),
                "release_year": meta.get("release_year"),
                "language": meta.get("language"),
                "runtime_min": meta.get("runtime_min"),
                "seasons": meta.get("seasons"),
                "rating": meta.get("rating"),
                "certification_in": meta.get("certification_in"),
                "intensity": meta.get("intensity"),
                "watch_with_pipe": meta.get("watch_with_pipe"),
                "genres_pipe": meta.get("genres_pipe"),
                "streaming_in_pipe": meta.get("streaming_in_pipe"),
                "free_to_watch": meta.get("free_to_watch"),
                "where_to_watch": json.loads(meta.get("where_to_watch_json") or "[]"),
                "hook": meta.get("hook"),
                "tmdb_url": meta.get("tmdb_url"),
                "document": doc,
            }
        )
    return results


def search_family_thriller(
    chroma_dir: Path,
    *,
    n_results: int = 5,
    embedder: Any | None = None,
    client: Any | None = None,
) -> list[dict[str, Any]]:
    """Search for family-friendly thrillers, filtering out adult-only ('A') titles."""
    # Fetch slightly wider semantic pool, then enforce family/thriller metadata checks cleanly
    candidates = search_chroma(
        "engaging suspense family thriller mystery suitable to watch with family",
        chroma_dir,
        n_results=max(25, n_results * 5),
        embedder=embedder,
        client=client,
    )
    filtered = [
        item
        for item in candidates
        if "|Thriller|" in (item.get("genres_pipe") or "")
        and "|Family|" in (item.get("watch_with_pipe") or "")
        and item.get("certification_in") != "A"
    ]
    return filtered[:n_results]
