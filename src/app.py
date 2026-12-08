"""Phase 7: Lightweight Python HTTP server connecting UI/index.html to Phase 4 & Phase 6."""

from __future__ import annotations

import json
import os
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.phase4_retrieve import retrieve_titles
from src.phase6_guardrails import check_input_guardrail, check_output_guardrail


UI_INDEX_PATH = ROOT_DIR / "UI" / "index.html"
CHROMA_DIR = Path(os.environ.get("CHROMA_DIR", str(ROOT_DIR / "data" / "chroma")))
CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "title_chunks.jsonl"

_MODEL_LOCK = threading.Lock()
_EMBEDDER: Any | None = None
_CHROMA_CLIENT: Any | None = None


def _get_lazy_backends() -> tuple[Any | None, Any | None]:
    """Load FastEmbed and ChromaDB once on the first request (keeps Render startup fast & <512 MB)."""
    global _EMBEDDER, _CHROMA_CLIENT
    if _EMBEDDER is not None and _CHROMA_CLIENT is not None:
        return _EMBEDDER, _CHROMA_CLIENT
    with _MODEL_LOCK:
        if _EMBEDDER is None and _CHROMA_CLIENT is None and CHROMA_DIR.exists():
            try:
                import chromadb
                from src.phase3_ingest import MODEL_NAME, create_embedder

                _EMBEDDER = create_embedder(os.environ.get("EMBEDDING_MODEL", MODEL_NAME))
                _CHROMA_CLIENT = chromadb.PersistentClient(path=str(CHROMA_DIR))
            except Exception:
                _EMBEDDER, _CHROMA_CLIENT = None, None
    return _EMBEDDER, _CHROMA_CLIENT


def _format_length(item: dict[str, Any]) -> str:
    if item.get("type") == "Series":
        seasons = item.get("seasons")
        if seasons and seasons > 0:
            return f"{seasons} Season{'s' if seasons != 1 else ''}"
        return "Series"
    runtime = item.get("runtime_min")
    if runtime and runtime > 0:
        return f"{runtime} min"
    return "Unknown"


def _to_ui_card(item: dict[str, Any], query: str) -> dict[str, Any]:
    platforms = [
        {
            "name": offer.get("platform_group") or "Unknown",
            "access": (
                "free"
                if offer.get("access_type") == "free"
                else (offer.get("access_type") or "subscription").replace("paid_or_", "")
            ),
        }
        for offer in (item.get("where_to_watch") or [])
    ]
    checked = "2026-11-21"
    if item.get("where_to_watch") and item["where_to_watch"][0].get("checked_date"):
        checked = item["where_to_watch"][0]["checked_date"]

    rating_val = item.get("rating")
    rating_str = f"{rating_val:.1f}" if isinstance(rating_val, (int, float)) and rating_val >= 0 else "N/A"

    return {
        "title_id": item.get("title_id"),
        "title": item.get("title") or "Untitled",
        "format": item.get("type") or "Movie",
        "year": str(item.get("year") or ""),
        "language": item.get("language") or "Unknown",
        "length": _format_length(item),
        "rating": rating_str,
        "cert": item.get("certification_in") or "Unknown",
        "hook": item.get("hook") or "",
        "why": f"Matches your request ({query}) with {item.get('intensity') or 'balanced'} intensity.",
        "checked": checked,
        "tmdb": item.get("tmdb_url") or "https://www.themoviedb.org/",
        "platforms": platforms,
    }


def handle_recommend(query: str) -> dict[str, Any]:
    """Run Phase 6 input guardrail -> Phase 4 retrieval -> Phase 6 output guardrail."""
    in_gate = check_input_guardrail(query)
    if not in_gate.allowed:
        return {
            "allowed": False,
            "reason": in_gate.reason,
            "message": in_gate.response_message,
            "cards": [],
            "relax_suggestions": [],
        }

    embedder, client = _get_lazy_backends()
    res = retrieve_titles(
        query,
        chroma_dir=CHROMA_DIR,
        chunks_jsonl_path=CHUNKS_PATH,
        n_results=5,
        embedder=embedder,
        client=client,
    )
    if res["count"] == 0:
        return {
            "allowed": True,
            "reason": "no_matches",
            "message": res["message"],
            "cards": [],
            "relax_suggestions": res["relax_suggestions"],
        }

    cards = [_to_ui_card(item, query) for item in res["results"]]
    out_gate = check_output_guardrail(
        answer_text=json.dumps(cards, ensure_ascii=False),
        retrieved_candidates=res["results"],
        recommended_ids=[c["title_id"] for c in cards if c.get("title_id")],
    )
    if not out_gate.allowed:
        return {
            "allowed": False,
            "reason": out_gate.reason,
            "message": out_gate.response_message,
            "cards": [],
            "relax_suggestions": [],
        }

    return {
        "allowed": True,
        "reason": "ok",
        "message": f"{len(cards)} picks matched",
        "cards": cards,
        "relax_suggestions": [],
    }


class MovieBuddyHandler(BaseHTTPRequestHandler):
    """HTTP handler serving UI/index.html and /api/recommend."""

    def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in ("/", "/index.html"):
            html = UI_INDEX_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if self.path == "/health":
            self._send_json({"status": "ok"})
            return
        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/recommend":
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
            return
        query = str(data.get("query") or "")
        self._send_json(handle_recommend(query))


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8888"))
    server = ThreadingHTTPServer((host, port), MovieBuddyHandler)
    print(f"Movie Buddy server listening on http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
