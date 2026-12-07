"""Phase 4: Deterministic two-stage hybrid retrieval over Phase 3 ChromaDB (no LLM)."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.phase3_ingest import COLLECTION_NAME, MODEL_NAME, create_embedder


LANGUAGES = (
    "English",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Kannada",
    "Korean",
    "Japanese",
    "Spanish",
    "French",
)

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "prime": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "mx player": "MX Player",
    "mubi": "MUBI",
    "apple tv": "Apple TV",
    "crunchyroll": "Crunchyroll",
    "aha": "aha",
    "sun nxt": "Sun NXT",
    "manoramamax": "ManoramaMAX",
    "lionsgate": "Lionsgate Play",
    "youtube": "YouTube",
    "vi movies": "Vi Movies and TV",
    "hungama": "Hungama Play",
    "shemaroo": "ShemarooMe",
}

WATCH_WITH_MAP = {
    "family": "Family",
    "parents": "Family",
    "kids": "Family",
    "friends": "Friends",
    "roommates": "Friends",
    "date": "Date",
    "alone": "Alone",
    "solo": "Alone",
}


@dataclass
class ParsedQuery:
    raw_query: str
    vibe_query: str
    languages: list[str] = field(default_factory=list)
    media_type: str | None = None
    free_to_watch: bool | None = None
    max_runtime_min: int | None = None
    min_runtime_min: int | None = None
    max_seasons: int | None = None
    min_year: int | None = None
    max_year: int | None = None
    era: str | None = None
    certification: str | None = None
    intensity: str | None = None
    platforms: list[str] = field(default_factory=list)
    watch_with: list[str] = field(default_factory=list)
    avoid_content: list[str] = field(default_factory=list)
    more_like_title: str | None = None


def parse_query(query: str) -> ParsedQuery:
    """Deterministically extract structured filters and vibe text from a user query."""
    text = " ".join(query.strip().split())
    lower = text.lower()
    parsed = ParsedQuery(raw_query=query, vibe_query=text)

    more_like = re.search(r"more like\s+['\"]?([^,'\"]+)['\"]?", lower)
    if more_like:
        parsed.more_like_title = more_like.group(1).strip()

    for lang in LANGUAGES:
        if re.search(rf"\b{re.escape(lang.lower())}\b", lower):
            parsed.languages.append(lang)

    if re.search(r"\b(series|show|shows|web series|mini-series|miniseries)\b", lower):
        parsed.media_type = "Series"
    elif re.search(r"\b(movie|movies|film|films|cinema)\b", lower):
        parsed.media_type = "Movie"

    if re.search(r"\b(free to watch|free|no subscription)\b", lower):
        parsed.free_to_watch = True

    under_hr = re.search(r"under\s+(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)\b", lower)
    under_min = re.search(r"under\s+(\d+)\s*(?:min|mins|minute|minutes)\b", lower)
    if under_hr:
        parsed.max_runtime_min = int(float(under_hr.group(1)) * 60)
    elif under_min:
        parsed.max_runtime_min = int(under_min.group(1))

    season_match = re.search(r"\b(\d+)\s+seasons?\b", lower)
    if season_match:
        parsed.max_seasons = int(season_match.group(1))

    decade_match = re.search(r"\b(19\d0|20\d0)s\b", lower)
    if decade_match:
        parsed.era = f"{decade_match.group(1)}s"
    after_year = re.search(r"\b(?:after|since|from)\s+(19\d{2}|20\d{2})\b", lower)
    if after_year:
        parsed.min_year = int(after_year.group(1))

    if re.search(r"\b(light|lighthearted|feel good|feel-good)\b", lower):
        parsed.intensity = "Light"
    elif re.search(r"\b(heavy|intense|dark)\b", lower):
        parsed.intensity = "Heavy"

    for alias, canonical in PLATFORM_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower) and canonical not in parsed.platforms:
            parsed.platforms.append(canonical)

    for key, val in WATCH_WITH_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", lower) and val not in parsed.watch_with:
            parsed.watch_with.append(val)

    if re.search(r"\b(no gore|avoid gore|without gore)\b", lower):
        parsed.avoid_content.append("Gore")
    if re.search(r"\b(no violence|avoid violence|without violence)\b", lower):
        parsed.avoid_content.append("Violence")

    return parsed


def build_chroma_where(parsed: ParsedQuery) -> dict[str, Any] | None:
    """Build a ChromaDB `where` filter dict for scalar facts, free_to_watch, and runtime."""
    clauses: list[dict[str, Any]] = []
    if parsed.media_type:
        clauses.append({"type": {"$eq": parsed.media_type}})
    if len(parsed.languages) == 1:
        clauses.append({"language": {"$eq": parsed.languages[0]}})
    elif len(parsed.languages) > 1:
        clauses.append({"language": {"$in": parsed.languages}})
    if parsed.free_to_watch is True:
        clauses.append({"free_to_watch": {"$eq": True}})
    if parsed.max_runtime_min is not None:
        clauses.append({"runtime_min": {"$gt": 0}})
        clauses.append({"runtime_min": {"$lte": parsed.max_runtime_min}})
    if parsed.max_seasons is not None:
        clauses.append({"seasons": {"$gt": 0}})
        clauses.append({"seasons": {"$lte": parsed.max_seasons}})
    if parsed.era:
        clauses.append({"era": {"$eq": parsed.era}})
    if parsed.min_year is not None:
        clauses.append({"release_year": {"$gte": parsed.min_year}})
    if parsed.intensity:
        clauses.append({"intensity": {"$eq": parsed.intensity}})
    if parsed.certification:
        clauses.append({"certification_in": {"$eq": parsed.certification}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(meta: dict[str, Any], parsed: ParsedQuery, exclude_id: str | None = None) -> bool:
    """Apply pipe-delimited and negative filters in Python."""
    if exclude_id and meta.get("title_id") == exclude_id:
        return False
    if parsed.platforms:
        streaming_pipe = meta.get("streaming_in_pipe") or ""
        if not any(f"|{p}|" in streaming_pipe for p in parsed.platforms):
            return False
    if parsed.watch_with:
        watch_pipe = meta.get("watch_with_pipe") or ""
        if not any(f"|{w}|" in watch_pipe for w in parsed.watch_with):
            return False
    if parsed.avoid_content:
        notes_pipe = meta.get("content_notes_pipe") or ""
        if any(f"|{note}|" in notes_pipe for note in parsed.avoid_content):
            return False
    return True


def _matches_where(meta: dict[str, Any], where: dict[str, Any] | None) -> bool:
    """Evaluate a ChromaDB-style `where` dict against a metadata dict (used by JSONL fallback)."""
    if not where:
        return True
    if "$and" in where:
        return all(_matches_where(meta, clause) for clause in where["$and"])
    for key, cond in where.items():
        val = meta.get(key)
        if "$eq" in cond and val != cond["$eq"]:
            return False
        if "$in" in cond and val not in cond["$in"]:
            return False
        if "$gt" in cond and (val is None or val <= cond["$gt"]):
            return False
        if "$gte" in cond and (val is None or val < cond["$gte"]):
            return False
        if "$lte" in cond and (val is None or val > cond["$lte"]):
            return False
    return True


def _lexical_score(query: str, document: str) -> float:
    """Lightweight token-overlap cosine-like score used only when ChromaDB/FastEmbed is unavailable."""
    q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    d_tokens = set(re.findall(r"[a-z0-9]+", document.lower()))
    if not q_tokens or not d_tokens:
        return 0.0
    overlap = len(q_tokens & d_tokens)
    return round(overlap / math.sqrt(len(q_tokens) * len(d_tokens)), 4)


def _format_pick(meta: dict[str, Any], score: float) -> dict[str, Any]:
    return {
        "title_id": meta.get("title_id"),
        "score": score,
        "title": meta.get("title"),
        "type": meta.get("type"),
        "year": meta.get("release_year"),
        "language": meta.get("language"),
        "runtime_min": meta.get("runtime_min"),
        "seasons": meta.get("seasons"),
        "rating": meta.get("rating"),
        "certification_in": meta.get("certification_in"),
        "intensity": meta.get("intensity"),
        "hook": meta.get("hook"),
        "where_to_watch": json.loads(meta.get("where_to_watch_json") or "[]"),
        "tmdb_url": meta.get("tmdb_url"),
    }


def _relaxation_suggestions(parsed: ParsedQuery, query_fn) -> list[str]:
    """Probe dropping one active filter at a time to suggest which constraint to relax."""
    suggestions: list[str] = []
    probes = [
        ("free_to_watch", "Remove 'free to watch'"),
        ("max_runtime_min", "Increase/remove runtime limit"),
        ("platforms", "Remove platform filter"),
        ("languages", "Broaden language filter"),
        ("intensity", "Remove intensity filter"),
    ]
    for attr, label in probes:
        val = getattr(parsed, attr)
        if not val:
            continue
        relaxed = ParsedQuery(**{**parsed.__dict__, attr: [] if isinstance(val, list) else None})
        hits = query_fn(relaxed)
        if hits:
            suggestions.append(f"{label} ({len(hits)} matches)")
    return suggestions


def retrieve_titles(
    query: str,
    *,
    chroma_dir: Path,
    chunks_jsonl_path: Path | None = None,
    n_results: int = 5,
    embedder: Any | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Run two-stage retrieval (ChromaDB when available, or JSONL fallback) with empty-match handling."""
    parsed = parse_query(query)
    backend = "chromadb"

    use_chroma = client is not None
    if not use_chroma and chroma_dir.exists():
        try:
            import chromadb  # noqa: F401

            use_chroma = True
        except ImportError:
            use_chroma = False

    if use_chroma:
        if embedder is None:
            embedder = create_embedder(MODEL_NAME)
        if client is None:
            import chromadb

            client = chromadb.PersistentClient(path=str(chroma_dir))
        collection = client.get_collection(name=COLLECTION_NAME)

        def _run_chroma(p: ParsedQuery) -> list[dict[str, Any]]:
            where = build_chroma_where(p)
            q_vec = [float(x) for x in next(iter(embedder.embed([p.vibe_query])))]
            kwargs: dict[str, Any] = {
                "query_embeddings": [q_vec],
                "n_results": 50,
                "include": ["metadatas", "distances"],
            }
            if where:
                kwargs["where"] = where
            raw = collection.query(**kwargs)
            metas = (raw.get("metadatas") or [[]])[0]
            dists = (raw.get("distances") or [[]])[0]
            picks = []
            for meta, dist in zip(metas, dists):
                if _passes_post_filters(meta, p):
                    picks.append(_format_pick(meta, round(1.0 - float(dist), 4)))
                if len(picks) >= n_results:
                    break
            return picks

        results = _run_chroma(parsed)
        relax_fn = _run_chroma
    else:
        if chunks_jsonl_path is None or not chunks_jsonl_path.is_file():
            raise ValueError("Neither ChromaDB nor fallback chunks JSONL is available.")
        backend = "jsonl_fallback"
        all_chunks = [json.loads(line) for line in chunks_jsonl_path.open("r", encoding="utf-8") if line.strip()]

        def _run_jsonl(p: ParsedQuery) -> list[dict[str, Any]]:
            where = build_chroma_where(p)
            scored = []
            for item in all_chunks:
                meta = item["metadata"]
                if _matches_where(meta, where) and _passes_post_filters(meta, p):
                    scored.append((_lexical_score(p.vibe_query, item["document"]), meta))
            scored.sort(key=lambda x: (x[0], x[1].get("rating") or 0.0), reverse=True)
            return [_format_pick(meta, score) for score, meta in scored[:n_results]]

        results = _run_jsonl(parsed)
        relax_fn = _run_jsonl

    if not results:
        return {
            "query": query,
            "backend": backend,
            "count": 0,
            "message": "Nothing in the 3,000-title dataset matches all of your filters.",
            "relax_suggestions": _relaxation_suggestions(parsed, relax_fn),
            "results": [],
        }

    return {
        "query": query,
        "backend": backend,
        "count": len(results),
        "message": f"Found {len(results)} matching title(s).",
        "relax_suggestions": [],
        "results": results,
    }
