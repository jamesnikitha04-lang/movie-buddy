"""CLI runner for Phase 2 chunking."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.phase2_chunk import run_phase2


def main() -> None:
    cleaned_path = ROOT_DIR / "data" / "processed" / "titles_cleaned.jsonl"
    output_dir = ROOT_DIR / "data" / "processed"
    report = run_phase2(cleaned_path, output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    chunks_path = Path(report["output_chunks_jsonl"])
    chunks = [json.loads(line) for line in chunks_path.open("r", encoding="utf-8")]
    movie_sample = next(c for c in chunks if c["metadata"]["type"] == "Movie")
    series_sample = next(c for c in chunks if c["metadata"]["type"] == "Series")

    print("\n=== Sample Chunk 1 (Movie) ===")
    print(json.dumps(movie_sample, ensure_ascii=False, indent=2))
    print("\n=== Sample Chunk 2 (Series) ===")
    print(json.dumps(series_sample, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
