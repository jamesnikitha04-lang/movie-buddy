"""Tests for Phase 1 loading and cleaning logic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.phase1_clean import clean_title_row, load_source_sheets, run_phase1


ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx"


def test_empty_file_raises_value_error(tmp_path: Path) -> None:
    empty = tmp_path / "empty.xlsx"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        load_source_sheets(empty)


def test_clean_title_row_normalizes_certificate_whitespace_and_lists() -> None:
    raw = {
        "title_id": " m_1 ",
        "type": "Movie",
        "title": "Sample\xa0Movie",
        "original_title": "Sample Movie",
        "language": "Kannada",
        "industry": "Sandalwood",
        "origin_country": "IN",
        "release_year": "2023",
        "era": "2020s",
        "runtime_min": "118",
        "length_bucket": "1.5 to 2 hrs",
        "seasons": "",
        "episodes": "",
        "binge_hours": "",
        "status": "",
        "certification_in": "   ",
        "genres": "Comedy, Drama, Comedy",
        "keywords": "friendship, campus\xa0life",
        "mood": "Feel good",
        "themes": "Friendship",
        "intensity": "Light",
        "watch_with": "Friends, Family",
        "content_notes": "",
        "hook": "A warm college story.",
        "overview": "Friends reunite.",
        "director_or_creator": "Director One",
        "top_cast": "Actor A, Actor B",
        "rating": "7.9",
        "vote_count": "1200",
        "popularity": "15.4",
        "streaming_in": "Amazon Prime Video, JioHotstar",
        "free_to_watch": "TRUE",
        "watch_page_url": "https://www.themoviedb.org/movie/1/watch?locale=IN",
        "poster_url": "https://image.tmdb.org/t/p/w342/a.jpg",
        "tmdb_url": "https://www.themoviedb.org/movie/1",
        "imdb_url": "https://www.imdb.com/title/tt0000001/",
        "has_plot": "TRUE",
        "search_text": "Sample Movie",
        "data_as_of": "2026-11-21",
    }
    cleaned = clean_title_row(raw)
    assert cleaned["title_id"] == "m_1"
    assert cleaned["title"] == "Sample Movie"
    assert cleaned["certification_in"] == "Unknown"
    assert cleaned["genres"] == ["Comedy", "Drama"]
    assert cleaned["keywords"] == ["friendship", "campus life"]
    assert cleaned["free_to_watch"] is True
    assert cleaned["release_year"] == 2023
    assert cleaned["runtime_min"] == 118
    assert cleaned["seasons"] is None
    assert len(cleaned["where_to_watch"]) == 2
    assert cleaned["where_to_watch"][0]["access_type"] == "free"


def test_run_phase1_on_starter_dataset(tmp_path: Path) -> None:
    assert DATASET_PATH.is_file() and DATASET_PATH.stat().st_size > 0
    out_dir = tmp_path / "processed"
    summary = run_phase1(DATASET_PATH, out_dir)
    assert summary["cleaned_title_rows"] == 3000
    assert summary["unknown_certificates"] == 1226
    assert summary["free_to_watch_count"] == 710
    jsonl_path = Path(summary["output_jsonl"])
    assert jsonl_path.is_file()
    lines = jsonl_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3000
    first = json.loads(lines[0])
    assert first["title_id"]
    assert first["certification_in"] != ""
