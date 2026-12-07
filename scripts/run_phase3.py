"""CLI runner for Phase 3: embed all chunks into data/chroma and run a family thriller search."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.phase3_ingest import create_embedder, ingest_chunks_to_chroma, search_family_thriller


def main() -> None:
    chunks_path = ROOT_DIR / "data" / "processed" / "title_chunks.jsonl"
    chroma_dir = ROOT_DIR / "data" / "chroma"

    embedder = create_embedder()
    summary = ingest_chunks_to_chroma(chunks_path, chroma_dir, embedder=embedder)
    print("=== Phase 3 Ingestion Summary ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    print("\n=== Sample Search: Family Thriller (Top 5) ===")
    picks = search_family_thriller(chroma_dir, n_results=5, embedder=embedder)
    for idx, pick in enumerate(picks, start=1):
        display = {
            "rank": idx,
            "title_id": pick["title_id"],
            "title": pick["title"],
            "type": pick["type"],
            "year": pick["release_year"],
            "language": pick["language"],
            "runtime_min": pick["runtime_min"],
            "seasons": pick["seasons"],
            "rating": pick["rating"],
            "certification_in": pick["certification_in"],
            "intensity": pick["intensity"],
            "score": pick["score"],
            "hook": pick["hook"],
            "where_to_watch": pick["where_to_watch"],
            "tmdb_url": pick["tmdb_url"],
        }
        print(json.dumps(display, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
