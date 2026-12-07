"""Phase 2: Build 1 enriched self-contained chunk per title with ChromaDB-safe metadata."""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any


def _to_pipe_str(items: list[str] | None) -> str:
    """Serialize a list of strings into a pipe-delimited string for exact substring checks."""
    if not items:
        return ""
    cleaned = [str(item).strip() for item in items if str(item).strip()]
    return f"|{'|'.join(cleaned)}|" if cleaned else ""


def build_chunk_document(record: dict[str, Any]) -> str:
    """Build enriched, spoiler-free embedding text for a single title (excluding content_notes)."""
    title = record["title"]
    original_title = record.get("original_title", "")
    title_part = f"{title} ({original_title})" if original_title and original_title != title else title

    header = (
        f"{title_part} — {record.get('release_year') or 'Unknown'} "
        f"{record.get('language', '')} {record.get('type', '')}"
    )
    if record.get("industry"):
        header += f" ({record['industry']})"

    sections = [header + "."]
    field_labels = (
        ("Era", record.get("era")),
        ("Genres", ", ".join(record.get("genres") or [])),
        ("Mood", ", ".join(record.get("mood") or [])),
        ("Themes", ", ".join(record.get("themes") or [])),
        ("Intensity", record.get("intensity")),
        ("Watch with", ", ".join(record.get("watch_with") or [])),
        ("Keywords", ", ".join(record.get("keywords") or [])),
        ("Director/Creator", ", ".join(record.get("director_or_creator") or [])),
        ("Cast", ", ".join(record.get("top_cast") or [])),
    )
    for label, value in field_labels:
        if value:
            sections.append(f"{label}: {value}.")

    hook = (record.get("hook") or "").strip()
    overview = (record.get("overview") or "").strip()
    if hook and hook != overview:
        sections.append(f"Hook: {hook}")
    if overview:
        sections.append(f"Overview: {overview}")

    return " ".join(sections)


def build_chunk_metadata(record: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Build ChromaDB-safe scalar/serialized metadata for hard filtering and card rendering."""
    return {
        "title_id": str(record["title_id"]),
        "type": str(record.get("type") or ""),
        "title": str(record.get("title") or ""),
        "original_title": str(record.get("original_title") or ""),
        "language": str(record.get("language") or ""),
        "industry": str(record.get("industry") or ""),
        "release_year": int(record["release_year"]) if record.get("release_year") is not None else -1,
        "era": str(record.get("era") or ""),
        "runtime_min": int(record["runtime_min"]) if record.get("runtime_min") is not None else -1,
        "seasons": int(record["seasons"]) if record.get("seasons") is not None else -1,
        "episodes": int(record["episodes"]) if record.get("episodes") is not None else -1,
        "binge_hours": float(record["binge_hours"]) if record.get("binge_hours") is not None else -1.0,
        "length_bucket": str(record.get("length_bucket") or ""),
        "certification_in": str(record.get("certification_in") or "Unknown"),
        "intensity": str(record.get("intensity") or ""),
        "free_to_watch": bool(record.get("free_to_watch", False)),
        "rating": float(record["rating"]) if record.get("rating") is not None else -1.0,
        "vote_count": int(record["vote_count"]) if record.get("vote_count") is not None else -1,
        "popularity": float(record["popularity"]) if record.get("popularity") is not None else -1.0,
        "data_as_of": str(record.get("data_as_of") or ""),
        "tmdb_url": str(record.get("tmdb_url") or ""),
        "watch_page_url": str(record.get("watch_page_url") or ""),
        "poster_url": str(record.get("poster_url") or ""),
        "hook": str(record.get("hook") or ""),
        "overview": str(record.get("overview") or ""),
        "streaming_in_pipe": _to_pipe_str(record.get("streaming_in")),
        "genres_pipe": _to_pipe_str(record.get("genres")),
        "mood_pipe": _to_pipe_str(record.get("mood")),
        "themes_pipe": _to_pipe_str(record.get("themes")),
        "watch_with_pipe": _to_pipe_str(record.get("watch_with")),
        "content_notes_pipe": _to_pipe_str(record.get("content_notes")),
        "where_to_watch_json": json.dumps(record.get("where_to_watch") or [], ensure_ascii=False),
    }


def build_chunk(record: dict[str, Any]) -> dict[str, Any]:
    """Create a single chunk payload containing id, document text, and ChromaDB metadata."""
    return {
        "id": str(record["title_id"]),
        "document": build_chunk_document(record),
        "metadata": build_chunk_metadata(record),
    }


def run_phase2(cleaned_jsonl_path: Path, output_dir: Path) -> dict[str, Any]:
    """Read Phase 1 cleaned titles, build chunks, save to data/processed, and return report."""
    if not cleaned_jsonl_path.is_file() or cleaned_jsonl_path.stat().st_size == 0:
        raise ValueError(f"Cleaned titles file missing or empty: {cleaned_jsonl_path}")

    chunks: list[dict[str, Any]] = []
    word_counts: list[int] = []
    char_counts: list[int] = []

    with cleaned_jsonl_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            chunk = build_chunk(record)
            chunks.append(chunk)
            word_counts.append(len(chunk["document"].split()))
            char_counts.append(len(chunk["document"]))

    output_dir.mkdir(parents=True, exist_ok=True)
    chunks_path = output_dir / "title_chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    sorted_words = sorted(word_counts)
    p95_idx = max(0, int(0.95 * len(sorted_words)) - 1)
    report = {
        "input_path": str(cleaned_jsonl_path),
        "output_chunks_jsonl": str(chunks_path),
        "total_chunks": len(chunks),
        "word_count_min": min(word_counts),
        "word_count_median": statistics.median(word_counts),
        "word_count_p95": sorted_words[p95_idx],
        "word_count_max": max(word_counts),
        "char_count_min": min(char_counts),
        "char_count_max": max(char_counts),
        "chunks_over_300_words": sum(1 for w in word_counts if w > 300),
    }
    report_path = output_dir / "chunking_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
