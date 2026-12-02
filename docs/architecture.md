# MatchMind AI — System Architecture

## 1. High-Level Overview

MatchMind AI is a modular, single-repository full-stack AI application designed without unnecessary microservices. It separates the **React + Vite** client from a **FastAPI** backend backed by **SQLite** (relational storage + JSON embeddings + conversation memory), **Sentence Transformers** (local 384-dimensional embeddings), **FAISS** (fast vector similarity search), and **Google Gemini** (`google-genai` SDK for structured outputs, explanations, and tool calling).

```mermaid
flowchart LR
    UI["React + Vite Frontend<br/>(7 Pages)"] -->|REST JSON / Multipart| API["FastAPI Backend<br/>(Routers + Pydantic)"]

    subgraph CoreServices["Core Backend Services"]
        RP["Resume Parser<br/>(pypdf + Gemini Structured)"]
        EMB["Embedding Service<br/>(all-MiniLM-L6-v2)"]
        RET["Retrieval Service<br/>(FAISS + Keyword Baseline)"]
        RNK["Ranking Service<br/>(Multi-Signal Weighted)"]
        AGT["Agent Service<br/>(Gemini + ToolDispatcher)"]
        MEM["Memory Service<br/>(Candidate-Isolated)"]
        EVL["Evaluation Service<br/>(P@K, R@K, NDCG@K)"]
    end

    API --> RP
    API --> RET
    API --> RNK
    API --> AGT
    API --> EVL

    RP --> LLM["Google Gemini API<br/>(google-genai SDK)"]
    AGT --> LLM
    AGT --> DISP["Controlled Tool Dispatcher<br/>(Allowlist + Pydantic Args)"]
    DISP --> RET
    DISP --> RNK
    AGT --> MEM

    EMB --> FAISS["FAISS IndexFlatIP<br/>(In-Memory Cosine Index)"]
    RET --> FAISS
    API --> DB[("SQLite Database<br/>Candidates, Jobs, Conversations")]
    MEM --> DB
```

## 2. Data & Embedding Lifecycle

1. **Startup Bootstrapping (`backend/app/main.py`)**:
   - Creates SQLite tables via SQLAlchemy (`init_db()`).
   - If `jobs` is empty, reads `data/sample_jobs.csv` through `CSVJobSource` and marks all seeded rows with `is_sample_data = True`.
   - Builds the in-memory `faiss.IndexFlatIP` vector index from persisted job embeddings.
2. **Change-Aware Embedding Caching (`backend/app/services/embedding_service.py`)**:
   - Every job and candidate stores a SHA-256 `content_hash` of its canonical searchable text (`build_searchable_text()`).
   - Updating unrelated metadata (e.g. `date_posted`) does **not** trigger re-embedding. Updating `title`, `description`, or `required_skills` changes the hash and regenerates only that record's 384-d vector, then refreshes the FAISS index.
3. **Resilient AI + Offline Mode**:
   - Semantic search, keyword baseline, multi-signal ranking, FAISS retrieval, SQLite memory, and offline evaluation all run 100% locally without an API key.
   - When `GEMINI_API_KEY` is present, Gemini powers structured resume extraction, natural-language filter parsing, tool-calling chat explanations, and job-match commentary. When absent or rate-limited, the backend clearly reports fallback mode instead of fabricating LLM output.

## 3. Extensible Job Data Source Pattern

`backend/app/services/job_source.py` defines an abstract `JobSource` base class with `fetch_jobs() -> List[JobCreate]`. Currently `CSVJobSource` implements CSV/seed loading. To integrate an external ATS or job board API later (e.g., Greenhouse, Lever, or Arbeitnow), implement a new `ExternalAPIJobSource(JobSource)` subclass and pass its normalized `JobCreate` items into `upsert_jobs(db, job_payloads, embedding_service)`—all embeddings, hashing, FAISS indexing, ranking, and search work automatically.

## 4. Security & Guardrails

- **Controlled Tool Execution (`backend/app/tools/dispatcher.py`)**: `AutomaticFunctionCallingConfig(disable=True)` ensures Gemini never invokes functions directly. Every tool call is checked against `APPROVED_TOOL_NAMES` and validated with a Pydantic argument model.
- **Candidate Data Isolation (`backend/app/services/memory_service.py` & `candidate_tools.py`)**: Conversations belong to a single `candidate_id`. Requests with a mismatched `candidate_id` receive HTTP `403 Forbidden`, and candidate-scoped tools refuse cross-candidate reads.
- **Hallucination Check (`backend/app/services/agent_service.py`)**: Any `job_id` cited in an assistant response is checked against `dispatcher.observed_job_ids` returned during that turn.
- **File Validation (`backend/app/routers/candidates.py`)**: Uploaded resumes must have `.pdf` extension, `%PDF` magic bytes, non-empty selectable text, and size <= 5 MB.
