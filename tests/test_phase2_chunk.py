"""Tests for Phase 2 chunking strategy and output."""

from __future__ import annotations

import json
from pathlib import Path

from src.phase2_chunk import build_chunk, run_phase2


ROOT_DIR = Path(__file__).resolve().parent.parent
CLEANED_PATH = ROOT_DIR / "data" / "processed" / "titles_cleaned.jsonl"


def test_build_chunk_excludes_content_notes_from_document_and_uses_scalar_metadata() -> None:
    sample = {
        "title_id": "m_99",
        "type": "Movie",
        "title": "Kantara",
        "original_title": "ಕಾಂತಾರ",
        "language": "Kannada",
        "industry": "Sandalwood",
        "release_year": 2022,
        "era": "2020s",
        "runtime_min": 148,
        "seasons": None,
        "episodes": None,
        "binge_hours": None,
        "length_bucket": "2 to 2.5 hrs",
        "certification_in": "UA",
        "genres": ["Action", "Drama"],
        "mood": ["Epic", "Tense"],
        "themes": ["Folklore"],
        "intensity": "Heavy",
        "watch_with": ["Friends"],
        "content_notes": ["Gore", "Violence"],
        "keywords": ["folklore", "forest"],
        "director_or_creator": ["Rishab Shetty"],
        "top_cast": ["Rishab Shetty"],
        "hook": "Same hook and overview.",
        "overview": "Same hook and overview.",
        "rating": 8.3,
        "vote_count": 500,
        "popularity": 20.0,
        "streaming_in": ["Amazon Prime Video"],
        "free_to_watch": False,
        "where_to_watch": [{"platform_group": "Amazon Prime Video", "access_type": "paid_or_subscription", "checked_date": "2026-11-21"}],
        "watch_page_url": "https://www.themoviedb.org/movie/99/watch?locale=IN",
        "poster_url": "https://image.tmdb.org/t/p/w342/x.jpg",
        "tmdb_url": "https://www.themoviedb.org/movie/99",
        "data_as_of": "2026-11-21",
    }
    chunk = build_chunk(sample)
    assert chunk["id"] == "m_99"
    assert "Gore" not in chunk["document"]
    assert "Hook:" not in chunk["document"]  # deduplicated when hook == overview
    assert "Overview: Same hook and overview." in chunk["document"]
    assert "ಕಾಂತಾರ" in chunk["document"]
    for val in chunk["metadata"].values():
        assert isinstance(val, (str, int, float, bool))
    assert chunk["metadata"]["seasons"] == -1
    assert chunk["metadata"]["content_notes_pipe"] == "|Gore|Violence|"


def test_run_phase2_produces_3000_valid_chunks(tmp_path: Path) -> None:
    assert CLEANED_PATH.is_file()
    report = run_phase2(CLEANED_PATH, tmp_path)
    assert report["total_chunks"] == 3000
    assert report["chunks_over_300_words"] == 0
    assert report["word_count_max"] <= 300

    chunks_path = Path(report["output_chunks_jsonl"])
    lines = chunks_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3000
    ids = set()
    for line in lines:
        item = json.loads(line)
        ids.add(item["id"])
        for val in item["metadata"].values():
            assert isinstance(val, (str, int, float, bool))
    assert len(ids) == 3000
