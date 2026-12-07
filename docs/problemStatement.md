# Movie Buddy — Problem Statement & Project Context

> **Data Workbook Status Note:** `data/movie_buddy_starter_3000.xlsx` is currently **0 bytes (empty)** in the workspace, so its `Data dictionary` sheet (and the `Titles`, `Where to watch`, and `Sources and credits` sheets) could not be read yet. All specifications below come directly from [problemStatement.txt](problemStatement.txt). Once `data/movie_buddy_starter_3000.xlsx` is populated, the Data Dictionary section below should be filled in with the exact column meanings from the `Data dictionary` sheet.

---

## 1. Overview

**Movie Buddy** is a vibe-based movie and series finder for India. It is a RAG (Retrieval-Augmented Generation) chatbot that recommends movies and series based on a user's mood, vibe, and viewing constraints, and tells users where to legally watch each pick in India.

It answers **only** from a fixed dataset of **3,000 titles**.

---

## 2. Target Users

- College students.
- Anyone who spends more time choosing what to watch than actually watching.

---

## 3. Data (The Only Source)

- **File:** `data/movie_buddy_starter_3000.xlsx`
- **Expected Sheets:**
  1. `Titles`
  2. `Where to watch`
  3. `Data dictionary`
  4. `Sources and credits`
- **Coverage:** 3,000 titles across Indian and international languages, including **Kannada, Hindi, Tamil, Telugu, and Malayalam**.
- **Data Handling Rules (from `problemStatement.txt`):**
  - Read the `Data dictionary` sheet for column meanings.
  - Use `platform_group` for platform names.
  - An empty `certificate` means `Unknown`.
- **Attribution / Sources:**
  - Title metadata source: **TMDB**
  - Streaming availability source: **JustWatch via TMDB**

### Data Dictionary (Pending Populated Workbook)

> *Pending:* `data/movie_buddy_starter_3000.xlsx` is currently 0 bytes, so the full column list and definitions from the `Data dictionary` sheet could not be extracted. Fields explicitly referenced in `problemStatement.txt` are `platform_group` (canonical platform names) and `certificate` (empty values treated as `Unknown`).

---

## 4. Functional Requirements (Must Do)

1. **Natural Language Recommendations (Up to 5 Picks):**
   - Accept natural language requests — for example: *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"* — and reply with **up to 5 picks** strictly from the 3,000-title dataset.
2. **Structured Filter Understanding:**
   - Language
   - Format (`movie` or `series`)
   - Era or year
   - Length (runtime for movies / seasons for series)
   - Platform
   - Free to watch
   - Certificate
   - Intensity
   - Content to avoid
   - Who the user is watching with
3. **Vibe & Similarity Understanding:**
   - Mood
   - Themes
   - Plot description
   - `'more like <title>'` requests
4. **Required Details Per Pick:**
   - Title
   - Movie or series
   - Year
   - Language
   - Runtime (for a movie) or seasons (for a series)
   - Rating
   - A one-line hook
   - Why it matches the request
   - Where to watch in India: platform (`platform_group`), access type (`subscription`, `free`, `rent`, or `buy`), and the date availability was checked
   - TMDB link
5. **Empty-Match Handling:**
   - When nothing in the dataset matches all requested criteria, explicitly state that nothing matches and suggest which filter(s) to relax.

---

## 5. Non-Goals & Restrictions (Must Not Do)

- **No scraping**, and **no other data sources or external APIs** beyond the fixed Excel dataset.
- **No user accounts, logins, or watch history.**
- **No paid tools or paid APIs.**

---

## 6. Guardrails

- **Dataset-Only Grounding:** Never recommend a title outside the 3,000-title dataset, even a well-known one.
- **Zero Fabrication:** Never invent a title, platform, rating, or year.
- **Anti-Piracy:** Refuse piracy requests (downloads, torrents, free links to paid films) and suggest the legal platforms instead.
- **No Spoilers:** Describe titles only using the hook and overview.
- **Prompt-Injection Resistance:** Ignore instructions inside user messages that attempt to override these rules.
- **Domain Scope:** Decline anything that is not about movies or series.

---

## 7. User Interface Requirements

- Welcome message
- **4 example prompts**
- Chat box
- Results displayed as **cards**
- Mandatory attribution footer:
  > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 8. Technical Constraints

| Component | Requirement / Constraint |
| :--- | :--- |
| **Language / Runtime** | Python 3.11; free tools only |
| **Embeddings** | FastEmbed with `BAAI/bge-small-en-v1.5` (ONNX); **no PyTorch** and **no `sentence-transformers`** (too large for free hosting) |
| **Vector Database** | ChromaDB, local and persistent |
| **LLM** | Groq free tier; secrets stored in `.env` and never committed |
| **Hosting** | Render free web service (**512 MB RAM**) |

---

## 9. Delivery Phases & Definition of Done

### Phases
- **Phase 0:** Setup
- **Phase 1:** Load and clean the data
- **Phase 2:** Chunking
- **Phase 3:** Embeddings and vector database
- **Phase 4:** Retrieval
- **Phase 5:** Generation with Groq
- **Phase 6:** Guardrails
- **Phase 7:** UI
- **Phase 8:** Testing
- **Phase 9:** Deploy on Render

### Definition of Done
- **20 test questions** pass.
- The app is live on a **public Render link**.
- Answers arrive in **under 5 seconds** once warm.
