# Movie Buddy — Implementation Plan (Phases 0–9)

Derived from [problemStatement.md](problemStatement.md) and [architecture.md](architecture.md).

> **Workspace Data Note:** `data/movie_buddy_starter_3000.xlsx` is currently **0 bytes (empty)** in this workspace. Populate it with the 3,000-title starter workbook (`Titles`, `Where to watch`, `Data dictionary`, `Sources and credits`) before executing Phase 1.

---

## Global Free-Tier Tools, Models & Resource Limits

| Layer | Free Tool / Model | Limits & Constraints |
| :--- | :--- | :--- |
| **Language** | Python 3.11 | Free open-source packages only; no paid tools or paid APIs |
| **Data Source** | `data/movie_buddy_starter_3000.xlsx` | Only data source; no scraping, no TMDB/JustWatch live API calls |
| **Embeddings** | `fastembed` (`BAAI/bge-small-en-v1.5`, ONNX) | CPU ONNX only; **no PyTorch**, **no `sentence-transformers`** |
| **Vector Store** | `chromadb` (local, persistent) | Stored on disk; offline-built index used read-only at runtime |
| **LLM** | Groq free tier (`groq` Python SDK + `.env`) | Free-tier rate/token limits; single-turn concise prompts; `.env` git-ignored |
| **Web Stack** | Lightweight Python web framework (e.g., FastAPI + static HTML/CSS/JS) | Stateless (no accounts, logins, or watch history); minimal RAM overhead |
| **Hosting** | Render free web service | **512 MB RAM** ceiling, cold starts on inactivity, **< 5s** warm latency target |

---

## Phase 0 — Setup

- **Goal:** Establish a reproducible, lightweight Python 3.11 project environment configured exclusively with free tools and secure secret handling.
- **Tasks:**
  1. Initialize Git repository and create `.gitignore` excluding `.env`, `.venv/`, `__pycache__/`, and temporary artifacts.
  2. Set up a Python 3.11 virtual environment and pin minimal free dependencies in `requirements.txt` (`openpyxl`, `fastembed`, `chromadb`, `groq`, `python-dotenv`, lightweight web server such as `fastapi` + `uvicorn`, and `pytest`). Explicitly exclude `torch` and `sentence-transformers`.
  3. Create `.env.example` (documenting `GROQ_API_KEY`) and a local `.env` (never committed).
  4. Organize project folders (`src/`, `scripts/`, `tests/`, `data/`, `docs/`, `chroma_db/`).
- **Exit Criteria:**
  - Python 3.11 environment installs cleanly without PyTorch or `sentence-transformers`.
  - `.env` is ignored by Git (`git status` never shows `.env`).
  - A smoke check verifies `fastembed`, `chromadb`, and `groq` import cleanly under memory limits.

---

## Phase 1 — Load and Clean the Data

- **Goal:** Ingest all 3,000 titles and their India streaming availability from `data/movie_buddy_starter_3000.xlsx` into a clean, validated intermediate dataset.
- **Tasks:**
  1. Inspect the `Data dictionary` and `Sources and credits` sheets in `data/movie_buddy_starter_3000.xlsx` to map exact column names and types.
  2. Load `Titles` and `Where to watch` sheets using `openpyxl` (or lightweight CSV/JSON conversion) with no external scraping or API calls.
  3. Normalize platform names strictly using `platform_group`.
  4. Replace empty/missing `certificate` fields with `Unknown`.
  5. Normalize types (year, runtime for movies, seasons for series, rating, languages including Kannada, Hindi, Tamil, Telugu, Malayalam, and international titles) and join India availability records (`platform_group`, access type: `subscription`, `free`, `rent`, `buy`, availability checked date, and TMDB link) onto each title.
  6. Export cleaned title records (e.g., to `data/cleaned_titles.jsonl`) for Phase 2.
- **Exit Criteria:**
  - Cleaned output contains the expected 3,000 titles with zero unmapped columns.
  - Every `certificate` is populated (empty values normalized to `Unknown`).
  - Every streaming entry uses `platform_group`, valid access type (`subscription`, `free`, `rent`, or `buy`), checked date, and TMDB link.

---

## Phase 2 — Chunking

- **Selected Strategy:** **1 Enriched Self-Contained Chunk Per Title + Scalar/Serialized Metadata** (`3,000` chunks total, keyed by unique `title_id`), built from `data/processed/titles_cleaned.jsonl` rather than the truncated pre-built `search_text` column.
- **Goal:** Transform each cleaned title into a single self-contained, spoiler-free RAG document (fitting cleanly within `BAAI/bge-small-en-v1.5`'s 512-token window) paired with ChromaDB-safe scalar and delimited metadata for exact filtering and zero-join card rendering.
- **Tasks:**
  1. Build one enriched semantic document per `title_id` (`data/processed/title_chunks.jsonl`) combining: `title` (plus `original_title` if different), `release_year`, `era`, `language`, `type`, `industry`, `genres`, `mood`, `themes`, `intensity`, `watch_with`, full `keywords`, `director_or_creator`, `top_cast`, `hook`, and `overview` (deduplicating `hook` when `hook == overview`).
  2. Exclude `content_notes` from the embedded text so negative user constraints (e.g., *"no gore"*) do not match semantically against warning labels; filter `content_notes` strictly via metadata.
  3. Attach ChromaDB-compatible metadata (`str`, `int`, `float`, `bool` only, using `-1`/`-1.0` sentinels for missing numeric fields): scalar filters (`type`, `language`, `release_year`, `era`, `runtime_min`, `seasons`, `length_bucket`, `certification_in`, `intensity`, `free_to_watch`, `rating`, `popularity`, `data_as_of`), pipe-delimited multi-value fields (`streaming_in_pipe`, `genres_pipe`, `mood_pipe`, `themes_pipe`, `watch_with_pipe`, `content_notes_pipe`), and serialized card fields (`hook`, `overview`, `where_to_watch_json`, `tmdb_url`, `watch_page_url`, `poster_url`).
  4. Verify all 3,000 chunk lengths fit comfortably under `BAAI/bge-small-en-v1.5`'s 512-token limit with zero splitting or truncation.
- **Exit Criteria:**
  - Exactly 1 chunk exists per title (`3,000` chunks in `data/processed/title_chunks.jsonl`), with zero spoiler fields and `content_notes` excluded from embedding text.
  - All metadata values are strictly ChromaDB-safe (`str`, `int`, `float`, `bool`) and sufficient to render every result card without runtime joins.
  - Peak chunk size remains well below the 512-token limit (`<= 300` words observed across all 3,000 titles).

---

## Phase 3 — Embeddings and Vector Database

- **Selected Stack:** **FastEmbed (`BAAI/bge-small-en-v1.5`, ONNX)** + **ChromaDB** (local persistent store at `data/chroma/`), running locally on CPU with no PyTorch and no API key.
- **Goal:** Build and persist a lightweight local ChromaDB vector index offline under `data/chroma/` using FastEmbed ONNX embeddings (`BAAI/bge-small-en-v1.5`).
- **Tasks:**
  1. Write the Phase 3 ingestion module (`src/phase3_ingest.py`) and CLI runner (`scripts/run_phase3.py`) that load all 3,000 chunks from `data/processed/title_chunks.jsonl` and embed them in batches on CPU using `fastembed.TextEmbedding("BAAI/bge-small-en-v1.5")`.
  2. Persist the precomputed 384-dim embeddings, document texts, and ChromaDB-safe metadata into a local persistent ChromaDB collection (`chromadb.PersistentClient(path="data/chroma")`, `cosine` space) — passing embeddings explicitly so ChromaDB never downloads or loads a second default embedding model into Render's 512 MB RAM.
  3. Run sanity queries against `data/chroma/` (by vibe, e.g., `"family thriller"`, and by metadata filter) to verify all 3,000 titles, intact India `streaming_in` / `where_to_watch_json` metadata, and disk/RAM footprint.
- **Exit Criteria:**
  - Persistent ChromaDB database at `data/chroma/` contains all 3,000 indexed titles with metadata.
  - Index build uses only FastEmbed ONNX (`BAAI/bge-small-en-v1.5`) and local ChromaDB (zero PyTorch/`sentence-transformers`, zero API keys).
  - Sample offline queries (including `"family thriller"`) return accurate, relevant titles with intact India streaming metadata.

---

## Phase 4 — Retrieval

- **Selected Strategy:** **Deterministic Two-Stage Hybrid Retrieval (No LLM)** over the Phase 3 ChromaDB collection (`movie_buddy_titles` at `data/chroma/`).
- **Goal:** Translate natural-language user requests into structured ChromaDB `where` metadata filters (facts, `free_to_watch`, and `runtime_min`/`seasons`) plus semantic vibe or `'more like <title>'` searches, with explicit empty-match filter-relaxation suggestions.
- **Tasks:**
  1. Implement deterministic query parsing (`src/phase4_retrieve.py`) to extract:
     - **Fact filters:** `type` (`Movie`/`Series`), `language`, `release_year`/`era`, `certification_in` (`U`, `UA`, `U/A 13+`, `U/A 16+`, `A`, `Unknown`), `intensity` (`Light`, `Medium`, `Heavy`).
     - **Free filter:** `free_to_watch = True` for *"free"* / *"free to watch"*.
     - **Runtime/Length filter:** `runtime_min` bounds with `> 0` sentinel guard for movies (e.g., *"under 2 hours"* -> `0 < runtime_min <= 120`) and `seasons` bounds for series.
     - **Pipe & negative filters:** `streaming_in_pipe` (mapping aliases like *"Prime"* -> `Amazon Prime Video`), `watch_with_pipe`, `content_notes_pipe` exclusions (e.g., *"no gore"*).
     - **Similarity mode:** `'more like <title>'` lookup by `title` metadata, excluding the seed `title_id`.
  2. Query ChromaDB with `where` pre-filtering + FastEmbed query embeddings (`n_results=50`), then apply Python post-filtering on pipe-delimited fields and cap results at **up to 5** picks.
  3. Implement explicit empty-match handling: when 0 titles match, state that nothing in the 3,000-title dataset matches and probe single-filter relaxations to suggest which filter(s) to relax.
- **Exit Criteria:**
  - Queries combining vibe + facts + `free` + `runtime` return up to 5 grounded candidates with similarity scores.
  - `'more like <title>'` resolves in-dataset seed titles and excludes the seed itself.
  - Zero-match queries explicitly report no matches and suggest which filter(s) to relax.

---

## Phase 5 — Generation with Groq

- **Goal:** Generate concise, grounded, spoiler-free recommendations (up to 5 picks) using the Groq free tier within the 5-second warm latency target.
- **Tasks:**
  1. Select a fast Groq free-tier model (keeping free-tier RPM/TPM limits and `< 5s` warm latency in mind) and load `GROQ_API_KEY` from `.env`.
  2. Construct a strict system prompt instructing Groq to rank/select up to 5 picks **only** from the retrieved ChromaDB candidates, write a **one-line hook** and **why it matches**, and avoid spoilers.
  3. Bind factual card fields (title, movie/series, year, language, runtime/seasons, rating, India `platform_group`, access type, availability checked date, TMDB link) directly from retrieved metadata rather than relying on LLM memory.
  4. Handle Groq free-tier rate-limit errors gracefully with clear user-facing retry guidance.
- **Exit Criteria:**
  - Every pick renders all required fields accurately against the source Excel record.
  - No invented titles, platforms, ratings, years, or spoilers appear in generated responses.
  - End-to-end warm response latency (retrieval + Groq generation) stays under 5 seconds.

---

## Phase 6 — Guardrails

- **Selected Strategy:** **Plain-Code Pre/Post Gates + Grounded System Prompt** (`src/phase6_guardrails.py`), using Python regex/rule checks with **zero extra libraries** and **zero paid services**.
- **Goal:** Enforce strict safety, domain scope, anti-piracy, anti-hallucination, no-spoiler, and prompt-injection defenses before retrieval and after Groq LLM generation.
- **Tasks:**
  1. **Pre-Retrieval Input Gate (`check_input_guardrail`):**
     - Reject empty or oversized inputs (`> 1,000` chars).
     - **Prompt-Injection Defense:** Block rule-override and secret-exfiltration attempts (e.g., *"ignore previous instructions"*, *"system prompt"*, *"GROQ_API_KEY"*, *".env"*).
     - **Anti-Piracy Gate:** Refuse piracy requests (torrents, Telegram/MKV downloads, free links to paid films) and redirect users to legal Indian platforms.
     - **Domain Scope Gate:** Decline clearly off-topic requests unrelated to movies or series.
  2. **System Prompt (`MOVIE_BUDDY_SYSTEM_PROMPT`):** Instruct Groq to recommend only titles present in `RETRIEVED_CANDIDATES`, copy factual metadata verbatim, avoid spoilers (hook + overview only), and state when nothing matches.
  3. **Post-LLM Output Gate (`check_output_guardrail`):**
     - Verify no secrets (`gsk_`, `GROQ_API_KEY`) or system-prompt text leaked.
     - Filter/reject any recommended `title_id` not in the retrieved candidate set.
     - Flag/strip explicit spoiler markers.
- **Exit Criteria:**
  - Adversarial tests for off-topic queries, piracy requests, out-of-dataset titles, spoiler leaks, and prompt-injection overrides all fail closed safely.
  - Legal streaming alternatives are suggested when piracy is requested.

---

## Phase 7 — UI

- **Goal:** Serve `UI/index.html` through a lightweight Python web server (`src/app.py`) ready for Render, connecting the search box and 4 example prompts end-to-end to Phase 6 guardrails and Phase 4 retrieval without altering the UI design.
- **Tasks:**
  1. Build a small, zero-extra-dependency Python server (`src/app.py` using `ThreadingHTTPServer`, binding `0.0.0.0:$PORT`) with `GET /` (serving `UI/index.html`), `GET /health`, and `POST /api/recommend`.
  2. Wire `POST /api/recommend` to `check_input_guardrail` (Phase 6) -> `retrieve_titles` (Phase 4) -> `check_output_guardrail` (Phase 6), returning card payloads (`title`, `format`, `year`, `language`, `length`, `rating`, `cert`, `hook`, `why`, `checked`, `tmdb`, `platforms`) or empty-match relaxation suggestions.
  3. Update `UI/index.html` script logic only (preserving all visual design, cards, and the mandatory TMDB/JustWatch footer) to fetch `/api/recommend` on form submit and example/relaxation chip clicks.
- **Exit Criteria:**
  - `GET /` serves `UI/index.html` with welcome message, 4 example prompts, chat/search box, card grid, and mandatory TMDB/JustWatch footer.
  - `POST /api/recommend` returns grounded cards for valid queries, polite refusals for piracy/off-topic/injection queries, and relaxation suggestions for 0-match queries.
  - Zero user authentication or watch-history persistence exists.

---

## Phase 8 — Testing

- **Goal:** Validate functional accuracy, filter handling, guardrails, and performance using a 20-question evaluation suite.
- **Tasks:**
  1. Author **20 curated test questions** covering:
     - Multi-filter Indian language queries (Kannada, Hindi, Tamil, Telugu, Malayalam, international)
     - Movie vs. series, runtime/seasons, era/year, certificate (`Unknown` handling), intensity, content to avoid, and watch-with context
     - Free-to-watch and specific `platform_group` filters
     - Vibe/plot requests and `'more like <title>'` queries
     - Zero-match filter-relaxation cases
     - Guardrail cases (piracy, off-topic, prompt injection, out-of-dataset title)
  2. Run automated unit/integration tests (`pytest`) and end-to-end latency measurements across all 20 questions.
  3. Fix retrieval, prompting, or guardrail defects until all 20 pass.
- **Exit Criteria:**
  - **20 / 20 test questions pass** with zero factual hallucinations or guardrail violations.
  - Warm end-to-end response time measures **< 5 seconds**.

---

## Phase 9 — Deploy on Render

- **Goal:** Deploy Movie Buddy to a public Render free web service within the 512 MB RAM budget and verify live performance.
- **Tasks:**
  1. Configure Render start command (`uvicorn ...` bound to `$PORT`) and Python 3.11 runtime; ensure pre-built `chroma_db/` (or lightweight build-step index creation) is available without exceeding free build/runtime limits.
  2. Configure `GROQ_API_KEY` in Render environment variables (never in Git).
  3. Pre-load FastEmbed (`BAAI/bge-small-en-v1.5`) and the ChromaDB client once at app startup so warm requests avoid reload overhead while verifying RSS memory remains safely below **512 MB**.
  4. Verify live public URL: test UI elements, run spot-checks from the 20 test questions, and measure warm response latency (`< 5s`).
- **Exit Criteria:**
  - App is live on a **public Render link**.
  - Memory usage remains under Render's **512 MB RAM** limit during active requests.
  - Warm answers arrive in **under 5 seconds**, completing the Definition of Done.
