"""Phase 1: Load and clean Movie Buddy dataset into data/processed."""

from __future__ import annotations

import csv
import json
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import openpyxl


EXPECTED_SHEETS = ("Titles", "Where to watch", "Data dictionary", "Sources and credits")
LIST_FIELDS = (
    "origin_country",
    "genres",
    "keywords",
    "mood",
    "themes",
    "watch_with",
    "content_notes",
    "director_or_creator",
    "top_cast",
    "streaming_in",
)


def _clean_str(value: Any) -> str:
    """Normalize whitespace and non-breaking spaces in string values."""
    if value is None:
        return ""
    text = str(value).replace("\xa0", " ").strip()
    return " ".join(text.split())


def _split_csv_list(value: Any) -> list[str]:
    """Split a comma-separated string into unique, trimmed non-empty items."""
    raw = _clean_str(value)
    if not raw:
        return []
    seen: set[str] = set()
    items: list[str] = []
    for part in raw.split(","):
        cleaned = _clean_str(part)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            items.append(cleaned)
    return items


def _parse_bool(value: Any) -> bool:
    """Convert TRUE/FALSE strings or booleans into Python bool."""
    if isinstance(value, bool):
        return value
    return _clean_str(value).upper() == "TRUE"


def _parse_int(value: Any) -> int | None:
    """Safely parse an integer, returning None when blank."""
    cleaned = _clean_str(value)
    if not cleaned:
        return None
    return int(float(cleaned))


def _parse_float(value: Any) -> float | None:
    """Safely parse a float, returning None when blank."""
    cleaned = _clean_str(value)
    if not cleaned:
        return None
    return float(cleaned)


def _load_xlsx_sheets(path: Path) -> dict[str, list[dict[str, Any]]]:
    """Load all sheets from an OpenXML .xlsx workbook as lists of row dicts."""
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheets: dict[str, list[dict[str, Any]]] = {}
        for sheet_name in workbook.sheetnames:
            ws = workbook[sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            header_raw = next(rows_iter, None)
            if not header_raw:
                sheets[sheet_name] = []
                continue
            headers = [_clean_str(h) for h in header_raw]
            records: list[dict[str, Any]] = []
            for row in rows_iter:
                if row is None or all(cell is None or _clean_str(cell) == "" for cell in row):
                    continue
                record = {
                    headers[idx]: row[idx] if idx < len(row) else None
                    for idx in range(len(headers))
                    if headers[idx]
                }
                records.append(record)
            sheets[sheet_name] = records
        return sheets
    finally:
        workbook.close()


def _load_tsv_fallback(path: Path) -> dict[str, list[dict[str, Any]]]:
    """Load a UTF-8 tab-separated dataset saved at path as the Titles table."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        rows = [dict(row) for row in reader]
    return {"Titles": rows}


def load_source_sheets(input_path: Path) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    """Load sheets from .xlsx workbook or TSV fallback, failing fast on empty files."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Source file not found: {input_path}")
    if input_path.stat().st_size == 0:
        raise ValueError(f"Source file is empty (0 bytes): {input_path}")

    if zipfile.is_zipfile(input_path):
        return "xlsx", _load_xlsx_sheets(input_path)
    return "tsv", _load_tsv_fallback(input_path)


def _index_where_to_watch(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group Where to watch rows by title_id using platform_group when available."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        title_id = _clean_str(row.get("title_id"))
        if not title_id:
            continue
        platform = _clean_str(row.get("platform_group") or row.get("platform") or row.get("provider"))
        access_type = _clean_str(row.get("access_type") or row.get("monetization_type")).lower()
        checked_date = _clean_str(row.get("data_as_of") or row.get("checked_date") or row.get("availability_checked_at"))
        offer = {
            "platform_group": platform,
            "access_type": access_type or None,
            "checked_date": checked_date or None,
        }
        grouped.setdefault(title_id, []).append(offer)
    return grouped


def clean_title_row(
    row: dict[str, Any],
    watch_offers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Clean and normalize a single title row according to project data rules."""
    cert = _clean_str(row.get("certification_in") or row.get("certificate")) or "Unknown"
    streaming_platforms = _split_csv_list(row.get("streaming_in"))
    if not streaming_platforms and watch_offers:
        streaming_platforms = list(dict.fromkeys(o["platform_group"] for o in watch_offers if o.get("platform_group")))

    free_to_watch = _parse_bool(row.get("free_to_watch"))
    data_as_of = _clean_str(row.get("data_as_of"))

    if watch_offers:
        where_to_watch = watch_offers
    else:
        where_to_watch = [
            {
                "platform_group": platform,
                "access_type": "free" if free_to_watch else "paid_or_subscription",
                "checked_date": data_as_of or None,
            }
            for platform in streaming_platforms
        ]

    cleaned: dict[str, Any] = {
        "title_id": _clean_str(row.get("title_id")),
        "type": _clean_str(row.get("type")),
        "title": _clean_str(row.get("title")),
        "original_title": _clean_str(row.get("original_title")),
        "language": _clean_str(row.get("language")),
        "industry": _clean_str(row.get("industry")),
        "origin_country": _split_csv_list(row.get("origin_country")),
        "release_year": _parse_int(row.get("release_year")),
        "era": _clean_str(row.get("era")),
        "runtime_min": _parse_int(row.get("runtime_min")),
        "length_bucket": _clean_str(row.get("length_bucket")),
        "seasons": _parse_int(row.get("seasons")),
        "episodes": _parse_int(row.get("episodes")),
        "binge_hours": _parse_float(row.get("binge_hours")),
        "status": _clean_str(row.get("status")),
        "certification_in": cert,
        "genres": _split_csv_list(row.get("genres")),
        "keywords": _split_csv_list(row.get("keywords")),
        "mood": _split_csv_list(row.get("mood")),
        "themes": _split_csv_list(row.get("themes")),
        "intensity": _clean_str(row.get("intensity")),
        "watch_with": _split_csv_list(row.get("watch_with")),
        "content_notes": _split_csv_list(row.get("content_notes")),
        "hook": _clean_str(row.get("hook")),
        "overview": _clean_str(row.get("overview")),
        "director_or_creator": _split_csv_list(row.get("director_or_creator")),
        "top_cast": _split_csv_list(row.get("top_cast")),
        "rating": _parse_float(row.get("rating")),
        "vote_count": _parse_int(row.get("vote_count")),
        "popularity": _parse_float(row.get("popularity")),
        "streaming_in": streaming_platforms,
        "free_to_watch": free_to_watch,
        "where_to_watch": where_to_watch,
        "watch_page_url": _clean_str(row.get("watch_page_url")),
        "poster_url": _clean_str(row.get("poster_url")),
        "tmdb_url": _clean_str(row.get("tmdb_url")),
        "imdb_url": _clean_str(row.get("imdb_url")),
        "has_plot": _parse_bool(row.get("has_plot")),
        "search_text": _clean_str(row.get("search_text")),
        "data_as_of": data_as_of,
    }
    return cleaned


def run_phase1(input_path: Path, output_dir: Path) -> dict[str, Any]:
    """Load all sheets, clean records, save to data/processed, and return summary."""
    source_format, sheets = load_source_sheets(input_path)
    missing_sheets = [name for name in EXPECTED_SHEETS if name not in sheets]

    titles_raw = sheets.get("Titles")
    if titles_raw is None:
        raise ValueError(f"Expected 'Titles' sheet in {input_path}, found: {list(sheets.keys())}")

    watch_index = _index_where_to_watch(sheets.get("Where to watch", []))

    cleaned_titles: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row in titles_raw:
        title_id = _clean_str(row.get("title_id"))
        if not title_id or title_id in seen_ids:
            continue
        seen_ids.add(title_id)
        cleaned_titles.append(clean_title_row(row, watch_index.get(title_id)))

    output_dir.mkdir(parents=True, exist_ok=True)
    cleaned_jsonl_path = output_dir / "titles_cleaned.jsonl"
    with cleaned_jsonl_path.open("w", encoding="utf-8") as handle:
        for record in cleaned_titles:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    for sheet_name in ("Where to watch", "Data dictionary", "Sources and credits"):
        if sheet_name in sheets:
            slug = sheet_name.lower().replace(" ", "_")
            extra_path = output_dir / f"{slug}.json"
            extra_path.write_text(
                json.dumps(sheets[sheet_name], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    summary = {
        "source_path": str(input_path),
        "source_format": source_format,
        "loaded_sheets": list(sheets.keys()),
        "missing_expected_sheets": missing_sheets,
        "raw_title_rows": len(titles_raw),
        "cleaned_title_rows": len(cleaned_titles),
        "unknown_certificates": sum(1 for r in cleaned_titles if r["certification_in"] == "Unknown"),
        "free_to_watch_count": sum(1 for r in cleaned_titles if r["free_to_watch"]),
        "type_counts": dict(Counter(r["type"] for r in cleaned_titles)),
        "language_counts": dict(Counter(r["language"] for r in cleaned_titles)),
        "output_jsonl": str(cleaned_jsonl_path),
    }
    report_path = output_dir / "cleaning_report.json"
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
