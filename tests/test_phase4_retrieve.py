"""Tests for Phase 4 deterministic query parsing, ChromaDB where filters, and empty-match handling."""

from __future__ import annotations

import json
from pathlib import Path

from src.phase4_retrieve import build_chroma_where, parse_query, retrieve_titles


ROOT_DIR = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "title_chunks.jsonl"


def test_parse_query_extracts_facts_free_and_runtime() -> None:
    parsed = parse_query("Something light about friendship, Kannada or Hindi, under 2 hours, free to watch")
    assert parsed.languages == ["Hindi", "Kannada"] or parsed.languages == ["Kannada", "Hindi"]
    assert parsed.free_to_watch is True
    assert parsed.max_runtime_min == 120
    assert parsed.intensity == "Light"

    where = build_chroma_where(parsed)
    assert where is not None and "$and" in where


def test_retrieve_titles_returns_empty_match_and_relaxation() -> None:
    res = retrieve_titles(
        "Kannada horror movie under 30 minutes free to watch",
        chroma_dir=ROOT_DIR / "data" / "nonexistent_chroma",
        chunks_jsonl_path=CHUNKS_PATH,
        n_results=5,
    )
    assert res["count"] == 0
    assert "Nothing in the 3,000-title dataset matches" in res["message"]
    assert len(res["relax_suggestions"]) >= 1


def test_retrieve_titles_compound_query_returns_up_to_5() -> None:
    res = retrieve_titles(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
        chroma_dir=ROOT_DIR / "data" / "nonexistent_chroma",
        chunks_jsonl_path=CHUNKS_PATH,
        n_results=5,
    )
    assert 1 <= res["count"] <= 5
    for item in res["results"]:
        assert item["language"] in ("Kannada", "Hindi")
        assert 0 < item["runtime_min"] <= 120
