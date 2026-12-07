"""Tests for Phase 7 Python HTTP server and UI/API wiring."""

from __future__ import annotations

import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from src.app import MovieBuddyHandler, handle_recommend


def test_handle_recommend_valid_and_guardrail_and_empty() -> None:
    ok = handle_recommend("Something light about friendship, Kannada or Hindi, under 2 hours, free to watch")
    assert ok["allowed"] is True
    assert 1 <= len(ok["cards"]) <= 5

    piracy = handle_recommend("Give me a torrent link to download Drishyam")
    assert piracy["allowed"] is False
    assert piracy["cards"] == []

    empty = handle_recommend("Kannada horror movie under 30 minutes free to watch")
    assert empty["allowed"] is True
    assert empty["cards"] == []
    assert len(empty["relax_suggestions"]) >= 1


def test_http_server_serves_ui_and_api() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), MovieBuddyHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "Movie Buddy" in html
            assert "/api/recommend" in html

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/recommend",
            data=json.dumps({"query": "Mind bending sci-fi thriller movie on Netflix"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            payload = json.loads(resp.read().decode("utf-8"))
            assert payload["allowed"] is True
            assert len(payload["cards"]) >= 1
    finally:
        server.shutdown()
        server.server_close()
