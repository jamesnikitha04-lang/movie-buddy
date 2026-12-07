"""CLI runner for Phase 4 retrieval: tests 3 questions and prints top 5 scores."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.phase4_retrieve import retrieve_titles


TEST_QUESTIONS = [
    "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
    "Mind bending sci-fi thriller movie on Netflix",
    "Kannada horror movie under 30 minutes free to watch",
]


def main() -> None:
    chroma_dir = ROOT_DIR / "data" / "chroma"
    chunks_path = ROOT_DIR / "data" / "processed" / "title_chunks.jsonl"

    for idx, question in enumerate(TEST_QUESTIONS, start=1):
        res = retrieve_titles(
            question,
            chroma_dir=chroma_dir,
            chunks_jsonl_path=chunks_path,
            n_results=5,
        )
        print(f"\n=== Question {idx}: {question} ===")
        print(f"Backend: {res['backend']} | Count: {res['count']} | Message: {res['message']}")
        if res["relax_suggestions"]:
            print("Relax suggestions:", res["relax_suggestions"])
        for rank, item in enumerate(res["results"], start=1):
            print(
                f"  {rank}. {item['title']} ({item['year']}, {item['language']}, "
                f"{item['type']}, {item['runtime_min']}m, rating {item['rating']}) "
                f"— score={item['score']}"
            )


if __name__ == "__main__":
    main()
