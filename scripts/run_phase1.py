"""CLI runner for Phase 1 data loading and cleaning."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.phase1_clean import run_phase1


def main() -> None:
    input_path = ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx"
    output_dir = ROOT_DIR / "data" / "processed"
    summary = run_phase1(input_path, output_dir)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    jsonl_path = Path(summary["output_jsonl"])
    print("\n=== Sample Cleaned Rows ===")
    with jsonl_path.open("r", encoding="utf-8") as handle:
        for idx, line in enumerate(handle):
            if idx >= 4:
                break
            row = json.loads(line)
            sample = {
                "title_id": row["title_id"],
                "type": row["type"],
                "title": row["title"],
                "language": row["language"],
                "release_year": row["release_year"],
                "runtime_min": row["runtime_min"],
                "seasons": row["seasons"],
                "certification_in": row["certification_in"],
                "rating": row["rating"],
                "streaming_in": row["streaming_in"],
                "free_to_watch": row["free_to_watch"],
                "data_as_of": row["data_as_of"],
            }
            print(f"Row {idx + 1}: {json.dumps(sample, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
