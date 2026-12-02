# MatchMind AI – Intelligent Job Matching & Recruitment Assistant

MatchMind AI is a full-stack, beginner-friendly AI engineering project demonstrating semantic job retrieval, multi-signal ranking, structured resume extraction, controlled LLM function calling, candidate-isolated conversation memory, and reproducible offline evaluation.

> **Important Note on Seeded Jobs:** The 25 jobs in `data/sample_jobs.csv` are clearly labeled demonstration data (`is_sample_data = true` and `[SAMPLE]` company prefix), not live job vacancies.

---

## Tech Stack

- **Frontend:** React 19 + Vite + React Router + Modern Responsive CSS
- **Backend:** Python 3.12/3.13 + FastAPI + Pydantic v2 + Uvicorn
- **Database:** SQLite + SQLAlchemy 2.x
- **Embeddings & Vector Index:** `sentence-transformers/all-MiniLM-L6-v2` (local) + `faiss-cpu` (`IndexFlatIP`)
- **LLM:** Google Gemini (`google-genai` official Python SDK)
- **PDF Extraction:** `pypdf`
- **Testing:** `pytest` + FastAPI `TestClient`

---

## Project Structure

```text
MatchMind/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, startup seeding, CORS, /api/health
│   │   ├── config.py            # Environment settings via pydantic-settings
│   │   ├── database.py          # SQLAlchemy engine & SQLite session
│   │   ├── models/              # Candidate, Job, Conversation, Message ORM models
│   │   ├── schemas/             # Pydantic request/response & LLM structured schemas
│   │   ├── routers/             # candidates, jobs, search, chat, evaluation routers
│   │   ├── services/            # resume_parser, embedding, retrieval, ranking, llm, agent, memory, evaluation
│   │   ├── tools/               # Approved recruitment tools + controlled ToolDispatcher
│   │   └── utils/               # logging_config, text_utils (cosine similarity, hashing, skill normalization)
│   ├── tests/                   # Comprehensive pytest suite
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/          # Navbar, JobCard, StatusBanner, LoadingSpinner
│   │   ├── hooks/               # useCandidate
│   │   ├── pages/               # Landing, Profile, Search, Recommended, JobDetail, Assistant, Evaluation
│   │   ├── services/            # Fetch API client
│   │   └── styles/              # Responsive SaaS stylesheet
│   ├── Dockerfile
│   └── package.json
├── data/
│   ├── sample_jobs.csv          # 25 realistic SAMPLE demonstration jobs
│   └── evaluation_dataset.json  # Curated evaluation queries, schema checks, hallucination tests
├── docs/
│   ├── architecture.md
│   ├── learning_guide.md
│   ├── interview_questions.md
│   └── evaluation.md
└── docker-compose.yml
```

---

## Setup Instructions (Local / Non-Docker)

### 1. Configure Environment Variables (Optional Gemini API Key)
1. Copy `backend/.env.example` to `backend/.env`:
   - **Windows PowerShell:**
     ```powershell
     Copy-Item backend\.env.example backend\.env
     ```
   - **macOS / Linux:**
     ```bash
     cp backend/.env.example backend/.env
     ```
2. Open `backend/.env` and set `GEMINI_API_KEY=<your_google_ai_studio_key>` (get one at https://aistudio.google.com/apikey).
   - If you leave `GEMINI_API_KEY=` blank, MatchMind AI still runs in **Local Mode** (semantic search, FAISS, ranking, SQLite memory, and evaluation work completely offline, and chat/resume parsing transparently use deterministic fallbacks).

### 2. Start the Backend (FastAPI)

**Windows PowerShell:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- FastAPI Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/health`

### 3. Start the Frontend (React + Vite)

Open a second terminal at the project root:
```powershell
cd frontend
npm install
npm run dev
```

- App URL: `http://localhost:5173`

---

## Setup Instructions (Docker)

1. Ensure `backend/.env` exists (copy from `backend/.env.example`).
2. From the project root:
   ```bash
   docker compose up --build
   ```
3. Open:
   - Frontend: `http://localhost:5173`
   - Backend API Docs: `http://localhost:8000/docs`

---

## Running Automated Tests

From `backend/`:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Feature Implementation Status

| Feature | Status | Notes |
|---|---|---|
| Candidate Profile CRUD & SQLite persistence | **Fully Implemented** | Stores skills, languages, education, experience, projects, roles, locations, and cached embeddings. |
| PDF Resume Upload + Pydantic Extraction | **Fully Implemented** | Uses `pypdf` + Gemini structured output with human review before saving; transparent deterministic fallback if no API key. |
| Job Database, 25 Sample Jobs, CRUD & CSV Import | **Fully Implemented** | Seeded automatically from `data/sample_jobs.csv`; all seeded records marked `is_sample_data = true`. Extensible `JobSource` ABC included. |
| Local Embeddings (`all-MiniLM-L6-v2`) & FAISS | **Fully Implemented** | Change-aware SHA-256 `content_hash` prevents redundant re-embedding on metadata updates. |
| Semantic Search vs. Keyword Baseline | **Fully Implemented** | FAISS `IndexFlatIP` cosine similarity + token-weighted lexical baseline comparison UI & API. |
| Multi-Signal Job Ranking & Personalization | **Fully Implemented** | Configurable weights (semantic, skills, experience, location) with explicit non-probability disclaimer. |
| LLM Recruitment Assistant & Tool Dispatcher | **Fully Implemented** | Controlled tool allowlist + Pydantic argument validation + hallucination ID check + honest fallback without API key. |
| Candidate-Isolated Conversation Memory | **Fully Implemented** | Persists messages & remembered preferences in SQLite; enforces `403 Forbidden` across different `candidate_id`s. |
| Offline Evaluation Module | **Fully Implemented** | Computes Precision@K, Recall@K, NDCG@K, schema compliance, and hallucination checks from `data/evaluation_dataset.json`. |
| External Live Job Board Connector | **Interface Only (Partial)** | Abstract `JobSource` class is ready in `backend/app/services/job_source.py`; no live external ATS credentials are wired. |

---

## Learning & Interview Documentation

- [System Architecture](docs/architecture.md)
- [Beginner's Learning Guide to LLM Engineering](docs/learning_guide.md)
- [Technical Interview Questions & Answers](docs/interview_questions.md)
- [Evaluation Methodology](docs/evaluation.md)
