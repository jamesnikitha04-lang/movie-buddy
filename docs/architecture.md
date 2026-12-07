# Movie Buddy — System Architecture

Derived from [problemStatement.md](problemStatement.md) (note: `data/movie_buddy_starter_3000.xlsx` is currently 0 bytes in the workspace, so exact column names beyond `platform_group` and `certificate` remain pending confirmation from its `Data dictionary` sheet).

---

## 1. System Overview

**Movie Buddy** is a vibe-based RAG chatbot for India that recommends up to **5 movies or series** strictly from a fixed **3,000-title** Excel dataset and shows where to legally watch them in India.

To stay within **Python 3.11**, **free tools only**, and **Render's 512 MB RAM** free tier while answering in **under 5 seconds** once warm, the architecture is split into two decoupled halves:

1. **Offline Ingestion Pipeline (Phases 1–3):** Loads, cleans, and chunks the workbook once, computes ONNX embeddings (`BAAI/bge-small-en-v1.5`) via FastEmbed, and persists vectors + structured metadata to local **ChromaDB**.
2. **Online Retrieval & Generation Pipeline (Phases 4–7):** Serves the stateless chat UI, runs input guardrails, extracts structured filters and vibe intent, queries local ChromaDB, generates grounded picks via **Groq (free tier)**, validates output rules, and renders title cards.

```mermaid
flowchart LR
    subgraph offline["Offline Ingestion (Phases 1 to 3)"]
        SRC[("Fixed Dataset<br/>data/movie_buddy_starter_3000.xlsx<br/>3,000 Titles")]
        PREP["Load & Clean<br/>Use platform_group<br/>Empty certificate -> Unknown"]
        CHUNK["Chunking<br/>1 Document per Title<br/>Text + Filter Metadata"]
        EMB1["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5<br/>No PyTorch"]
        DB[("Local Persistent ChromaDB<br/>Vectors + Metadata")]

        SRC --> PREP --> CHUNK --> EMB1 --> DB
    end

    subgraph online["Online Retrieval & Generation (Phases 4 to 7)"]
        UI["Chat UI<br/>Welcome, 4 Prompts, Cards,<br/>TMDB & JustWatch Footer"]
        GIN{"Input Guardrails<br/>Movies/Series Only?<br/>No Piracy or Injection?"}
        PARSE["Query Parsing<br/>Structured Filters & Vibe<br/>or 'more like &lt;title&gt;'"]
        EMB2["FastEmbed ONNX<br/>Embed Query"]
        RET["ChromaDB Retrieval<br/>Metadata Filters + Vector Search"]
        EMPTY["Empty-Match Handler<br/>Suggest Filter to Relax"]
        LLM["Groq Free Tier LLM<br/>Select Up to 5 Picks<br/>Hook & Why It Matches"]
        GOUT{"Output Guardrails<br/>Dataset-Only, No Spoilers,<br/>No Invented Facts"}

        UI --> GIN
        GIN -->|"Blocked / Off-Topic / Piracy"| UI
        GIN -->|"Allowed"| PARSE --> EMB2 --> RET
        DB -.->|"Read-Only Index"| RET
        RET -->|"0 Matches"| EMPTY --> UI
        RET -->|"1+ Candidates"| LLM --> GOUT --> UI
    end
```

---

## 2. Offline Ingestion Pipeline (Phases 1–3)

Offline ingestion runs ahead of serving traffic (at build/prep time) so heavy spreadsheet parsing and batch embedding never consume Render's 512 MB runtime memory.

```mermaid
flowchart TD
    A["Input Workbook<br/>data/movie_buddy_starter_3000.xlsx"] --> B["Read Four Sheets<br/>Titles, Where to watch,<br/>Data dictionary, Sources and credits"]
    B --> C["Schema Mapping & Cleaning<br/>Apply Data dictionary meanings<br/>Normalize platform_group names<br/>Set empty certificate to Unknown"]
    C --> D["Join India Availability<br/>Attach platform_group, access type<br/>(subscription, free, rent, buy),<br/>checked date, TMDB link"]
    D --> E["Per-Title Chunking<br/>One self-contained record per title<br/>Hook & overview only (no spoilers)"]
    E --> F["Build Dual Payload<br/>Embed Text: title, language, vibe,<br/>themes, plot overview<br/>Metadata: type, year, runtime/seasons,<br/>rating, certificate, platforms, access"]
    F --> G["Batch Embed with FastEmbed<br/>BAAI/bge-small-en-v1.5 (ONNX)<br/>No PyTorch / sentence-transformers"]
    G --> H[("Persist Local ChromaDB<br/>Disk-backed vector collection<br/>3,000 indexed titles")]
```

### Offline Stage Details

- **Phase 1 — Load & Clean:**
  - `data/movie_buddy_starter_3000.xlsx` is the **only** data source (no scraping, no external APIs).
  - Read `Titles`, `Where to watch`, `Data dictionary`, and `Sources and credits`.
  - Normalize streaming platform names using `platform_group` and replace empty `certificate` values with `Unknown`.
- **Phase 2 — Chunking:**
  - Represent each of the 3,000 titles as a single self-contained document so every retrieved result carries complete facts (format, year, language, runtime or seasons, rating, overview, India streaming options, checked date, TMDB link).
  - Store **hook and overview only** (never spoiler details).
- **Phase 3 — Embeddings & Vector Store:**
  - Use **FastEmbed** (`BAAI/bge-small-en-v1.5`, ONNX runtime) — lightweight enough for free-tier hosting without PyTorch or `sentence-transformers`.
  - Persist embeddings and filterable metadata into a local **ChromaDB** directory committed/packaged for read-only runtime queries.

---

## 3. Online Retrieval & Generation Pipeline (Phases 4–7)

The online pipeline processes stateless user queries in Python 3.11 (no user accounts, no logins, no watch history) and targets **< 5 seconds** warm response time.

```mermaid
flowchart TD
    Q["User Natural Language Request<br/>e.g. 'Something light about friendship,<br/>Kannada or Hindi, under 2 hours, free to watch'"] --> IG{"Input Guardrail Gate<br/>1. About movies or series?<br/>2. Piracy/download/torrent?<br/>3. Prompt injection attempt?"}

    IG -->|"Not movies/series"| D1["Polite Refusal<br/>Movies & series only"]
    IG -->|"Piracy request"| D2["Refuse Piracy<br/>Suggest legal India platforms"]
    IG -->|"Prompt injection"| D3["Strip/Ignore Rule Overrides<br/>Keep system rules active"] --> EXT

    IG -->|"Valid request"| EXT["Extract Filters & Vibe<br/>Filters: language, movie/series, era/year,<br/>length, platform, free, certificate,<br/>intensity, avoid, watch-with<br/>Vibe: mood, themes, plot, 'more like &lt;title&gt;'"]

    EXT --> ML{"Is it a<br/>'more like &lt;title&gt;' query?"}
    ML -->|"Yes"| LOOK["Lookup Seed Title in ChromaDB<br/>Use seed vibe/overview + active filters"]
    ML -->|"No"| QEMB["Embed Query Vibe<br/>FastEmbed BAAI/bge-small-en-v1.5"]

    LOOK --> QRY["ChromaDB Hybrid Query<br/>Metadata Filters + Top-K Similarity"]
    QEMB --> QRY

    QRY --> CNT{"Any Matches<br/>in Dataset?"}
    CNT -->|"No (0 matches)"| REL["No-Match Response<br/>Explain nothing matched &<br/>suggest which filter to relax"]
    CNT -->|"Yes (1+ matches)"| GROQ["Groq Free-Tier LLM<br/>Pick up to 5 best matches<br/>Write 1-line hook & why it matches"]

    GROQ --> OG{"Output Guardrails<br/>All picks inside dataset?<br/>No invented rating/year/platform?<br/>No spoilers?"}
    OG -->|"Pass"| OUT["Render Up to 5 Result Cards<br/>Title, Type, Year, Language, Runtime/Seasons,<br/>Rating, Hook, Why It Matches,<br/>India Platform + Access + Checked Date,<br/>TMDB Link + Mandatory Footer"]
```

### Online Stage Details

- **Phase 4 — Retrieval & Filter Understanding:**
  - Parses structured constraints: `language` (including Kannada, Hindi, Tamil, Telugu, Malayalam, and international), `movie` or `series`, `era/year`, `length` (runtime or seasons), `platform` (`platform_group`), `free to watch`, `certificate` (including `Unknown`), `intensity`, `content to avoid`, and `who they are watching with`.
  - Handles vibe queries (mood, themes, plot description) and `'more like <title>'` similarity lookups against the 3,000-title index.
  - When **0 titles** match the combined constraints, short-circuits before generation and suggests which filter(s) to relax.
- **Phase 5 — Generation with Groq:**
  - Uses the **Groq free tier** with API key stored in `.env` (never committed).
  - Receives only the retrieved ChromaDB records and produces up to 5 picks with a **one-line hook** and **why it matches**, while factual fields (title, year, language, runtime/seasons, rating, India `platform_group`, access type `subscription`/`free`/`rent`/`buy`, checked date, TMDB link) remain anchored to dataset metadata.
- **Phase 6 — Guardrails:**
  - **Dataset-only:** Never recommend outside the 3,000 titles.
  - **No fabrication:** Never invent a title, platform, rating, or year.
  - **Anti-piracy:** Refuse downloads, torrents, or free links to paid films; offer legal platforms instead.
  - **No spoilers:** Hook and overview only.
  - **Prompt-injection & domain scope:** Ignore rule-override instructions in user prompts and decline non-movie/series topics.
- **Phase 7 — Web UI:**
  - Welcome message, **4 example prompts**, chat input box, card-based results (max 5 picks), and mandatory footer:
    `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 4. Tech Constraints & Delivery Roadmap (Phases 0–9)

```mermaid
flowchart LR
    P0["Phase 0<br/>Setup & .env"] --> P1["Phase 1<br/>Load & Clean Excel"]
    P1 --> P2["Phase 2<br/>Chunking"]
    P2 --> P3["Phase 3<br/>FastEmbed + ChromaDB"]
    P3 --> P4["Phase 4<br/>Retrieval"]
    P4 --> P5["Phase 5<br/>Groq Generation"]
    P5 --> P6["Phase 6<br/>Guardrails"]
    P6 --> P7["Phase 7<br/>Chat UI & Cards"]
    P7 --> P8["Phase 8<br/>20 Test Questions"]
    P8 --> P9["Phase 9<br/>Render Deploy<br/>(&lt; 5s Warm, 512 MB RAM)"]
```

| Constraint | Architecture Decision |
| :--- | :--- |
| **Free Tools Only** | Python 3.11, FastEmbed (ONNX), local ChromaDB, Groq free tier, Render free web service |
| **512 MB RAM Ceiling** | Offline indexing + ONNX embeddings (no PyTorch, no `sentence-transformers`) |
| **Latency (< 5s Warm)** | Local persistent ChromaDB + single-turn Groq inference |
| **Verification Gate** | 20 test questions passing + live public Render URL |
