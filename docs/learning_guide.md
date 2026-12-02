# MatchMind AI — Beginner's Learning Guide to LLM Engineering

Welcome! This guide was written specifically for a student or junior engineer preparing to explain **MatchMind AI** in technical interviews for an AI engineering or recruitment startup internship.

---

## Part 1: Core LLM & AI Engineering Concepts (1–16)

### 1. What an LLM Is
A **Large Language Model (LLM)** is a neural network (based on the Transformer architecture) trained on massive corpora of text and code to predict the next token given a sequence of previous tokens. In MatchMind AI, we use Google's **Gemini** (`gemini-2.5-flash` via the official `google-genai` SDK) not as a database of jobs, but as a **reasoning, extraction, and explanation engine** grounded in our own SQLite records.

### 2. What Tokens and Context Windows Are
- **Tokens** are the sub-word units an LLM reads and writes (roughly 3–4 characters or ~0.75 words in English). For example, `"FastAPI"` might be 2 tokens.
- **Context Window** is the maximum number of tokens the model can process in a single request (system prompt + conversation history + tool results + user query + model response).
- **Why this matters in MatchMind AI**: Instead of stuffing all 25+ job descriptions into the prompt (which wastes tokens and hurts accuracy as the database grows), we **retrieve only the top 5 relevant jobs** via FAISS and send concise snippets (`memory_service.py` also limits recent history to 10–12 turns).

### 3. How Prompts Work
A prompt is the structured input text sent to the LLM. In MatchMind AI we separate:
- **System Instruction**: Sets strict rules ("Cite only exact `job_id`s from tool results; never invent companies or hiring probabilities").
- **Conversation Context**: Recent user/assistant turns and remembered preferences.
- **Task Input**: The current user message or resume text.

### 4. What Embeddings Are
An **embedding** is a fixed-length list of floating-point numbers (in our app, **384 numbers** from `sentence-transformers/all-MiniLM-L6-v2`) that represents the *semantic meaning* of a piece of text as a point in geometric space. Texts with similar meanings ("building conversational assistants" and "developing LLM chatbot workflows") sit close together in that 384-dimensional space, even if they share zero exact words.

### 5. How Cosine Similarity Works
Once two texts are converted into vectors $A$ and $B$, **cosine similarity** measures the cosine of the angle $\theta$ between them:
$$\cos(\theta) = \frac{A \cdot B}{\|A\| \|B\|}$$
- `1.0` = identical direction (very similar meaning)
- `0.0` = perpendicular (unrelated)
- Because `EmbeddingService` asks Sentence Transformers for **L2-normalized** vectors (`normalize_embeddings=True`, so $\|A\| = \|B\| = 1$), cosine similarity simplifies to a fast **dot product**: $A \cdot B$. That is why we use `faiss.IndexFlatIP` (Inner Product)!

### 6. Keyword Search vs. Semantic Search
- **Keyword Search (`keyword_search_jobs`)**: Splits text into tokens and checks exact word overlap. Fast and exact for specific names (`"PostgreSQL"`), but fails when phrasing differs (`"semantic document retrieval"` won't match `"nearest-neighbor vector search"`).
- **Semantic Search (`semantic_search_jobs`)**: Converts the query into a 384-d vector and searches by meaning. MatchMind AI provides a side-by-side comparison endpoint (`/api/search/compare`) so you can see both in action.

### 7. What Vector Databases Are
A **vector database / vector index** stores high-dimensional embedding vectors and runs fast nearest-neighbor similarity search. In MatchMind AI:
- **SQLite** stores the source-of-truth text and JSON embeddings persistently.
- **FAISS (`IndexFlatIP`)** acts as a lightweight, fast in-memory vector index rebuilt from SQLite on startup and updated when jobs change.

### 8. What RAG Is and How Retrieval Works
**RAG (Retrieval-Augmented Generation)** means:
1. **Retrieve** factual, up-to-date records from your own database (semantic search over jobs).
2. **Augment** the LLM prompt with those retrieved records.
3. **Generate** a grounded explanation or recommendation.
RAG prevents the LLM from guessing or relying on outdated training data.

### 9. What an AI Agent Is
An AI **agent** goes beyond single-turn text generation: it reasons over a user's goal, **decides which tools to call**, observes the tool outputs, and iterates until it has enough verified facts to answer. In `agent_service.py`, Gemini runs a multi-step loop (`max_steps=6`) where it can search jobs, inspect a candidate profile, fetch job details, and compare candidate-to-job scores before answering.

### 10. What Function / Tool Calling Is
**Function calling** lets the developer declare approved Python functions (with typed parameter schemas) to the LLM. Instead of guessing an answer, the LLM emits a structured request like:
`search_jobs(query="Python AI engineer", location="Remote", experience_level="Entry-Level")`.
Critically, in MatchMind AI we disable automatic SDK execution and route every call through `ToolDispatcher`, which checks an allowlist (`APPROVED_TOOL_NAMES`) and validates every argument with Pydantic before running anything.

### 11. How Structured Outputs and Pydantic Validation Work
LLMs naturally output free-form text, which is fragile to parse with regex. **Structured Outputs** (`response_mime_type="application/json"`, `response_schema=ExtractedResumeProfile`) constrain Gemini to produce valid JSON matching our **Pydantic** model (`ExtractedResumeProfile` or `StructuredSearchFilter`). Pydantic then validates types, lengths, and numeric bounds (`0 <= years_of_experience <= 60`), rejecting malformed data cleanly.

### 12. How Conversation Memory Works
Stateless LLM APIs forget everything after each HTTP request. In `memory_service.py`:
- Every chat belongs to a `conversation_id` owned by a single `candidate_id` (enforcing user isolation).
- Messages and `remembered_preferences` (such as `preferred_location: "Remote"`) are persisted in SQLite.
- When a user later asks *"What about Bengaluru?"* or *"Show backend roles too"*, the assistant loads prior messages and remembered preferences so it maintains context.

### 13. How Job Ranking Works
Pure semantic similarity isn't enough for hiring—someone might have great semantic description similarity to a *Senior* role despite being *Entry-Level*, or live in a different city. `ranking_service.py` computes a transparent weighted score:
$$\text{Final Score} = w_{\text{sem}} S_{\text{semantic}} + w_{\text{skill}} S_{\text{skills}} + w_{\text{exp}} S_{\text{experience}} + w_{\text{loc}} S_{\text{location}}$$
Weights are configurable in the UI and API, and every result includes an explicit disclaimer that scores are relevance heuristics—**not probabilities of being hired**.

### 14. How LLM Evaluation Works
Instead of guessing whether changes improved the system, `evaluation_service.py` runs repeatable tests against `data/evaluation_dataset.json`:
1. Retrieval quality (Semantic vs. Keyword baseline).
2. Schema validation pass rate (valid and intentionally invalid JSON payloads).
3. Hallucination guard checks (detecting fabricated `job_id`s not returned by tools).

### 15. How Precision@K, Recall@K, and NDCG@K Work
- **Precision@K**: Out of the top $K$ results shown, what fraction are actually relevant? (Measures result cleanliness.)
- **Recall@K**: Out of all relevant jobs in the database, what fraction made it into the top $K$? (Measures coverage.)
- **NDCG@K**: *Normalized Discounted Cumulative Gain* checks ranking **order** using graded relevance (`3` = ideal, `2` = good, `1` = partial). Putting a grade-3 job at Rank #1 scores higher than putting it at Rank #5.

### 16. How Each Component Connects
1. Candidate uploads PDF → `pypdf` extracts text → Gemini (`response_schema=ExtractedResumeProfile`) structures it → User reviews/edits → Saved to SQLite + embedded by `all-MiniLM-L6-v2`.
2. Sample/CSV jobs → Saved to SQLite with SHA-256 `content_hash` → Embedded once → Indexed in FAISS `IndexFlatIP`.
3. User searches or chats → `StructuredSearchFilter` parsed → `ToolDispatcher` executes `search_jobs` / `compare_candidate_to_job` → `ranking_service` scores signals → Gemini explains matches & skill gaps → Hallucination check verifies cited `job_id`s → Turn saved to SQLite memory.

---

## Part 2: Feature-by-Feature Deep Dive

### Feature 1: Candidate Profile & Resume Parsing
- **Purpose**: Turn unstructured PDF resumes into structured, editable candidate profiles.
- **Files**: [candidates.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/routers/candidates.py), [resume_parser.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/resume_parser.py), [candidate.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/schemas/candidate.py)
- **Simple Example**: Upload `resume.pdf` → `pypdf` extracts `"Priya... Python, FastAPI..."` → Gemini returns `{"programming_languages": ["Python"], "skills": ["FastAPI"], ...}` → UI populates editable fields before `POST /api/candidates`.
- **Why This Tech**: `pypdf` is pure-Python and lightweight; Pydantic guarantees valid schema types; human-in-the-loop review prevents extraction errors from silently entering the database.

### Feature 2: Job Database & CSV Ingestion
- **Purpose**: Store realistic demonstration jobs cleanly and support extensible ingestion.
- **Files**: [job.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/models/job.py), [job_source.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/job_source.py), [sample_jobs.csv](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/data/sample_jobs.csv)
- **Why This Tech**: SQLite + SQLAlchemy requires zero external DB setup for beginners while teaching relational modeling; the `JobSource` ABC cleanly isolates CSV loading from future external APIs.

### Feature 3 & 4: Local Embeddings & Semantic Search
- **Purpose**: Search jobs by conceptual meaning without paid embedding API costs or redundant recomputation.
- **Files**: [embedding_service.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/embedding_service.py), [retrieval_service.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/retrieval_service.py), [text_utils.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/utils/text_utils.py)
- **Why This Tech**: `all-MiniLM-L6-v2` is fast (~384 dims) on CPU, free, and runs locally; SHA-256 `content_hash` ensures unchanged jobs never waste compute regenerating embeddings.

### Feature 5: Multi-Signal Job Ranking
- **Purpose**: Combine semantic meaning with practical hiring constraints (skills, experience, location).
- **Files**: [ranking_service.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/ranking_service.py), [RecommendedJobsPage.jsx](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/frontend/src/pages/RecommendedJobsPage.jsx)
- **Why This Tech**: Transparent additive weighted scoring is easy to debug, explain to candidates, and calibrate per company without black-box bias.

### Feature 6 & 7: Conversational AI Assistant & Memory
- **Purpose**: Natural-language recruitment chat with safe tool calling and persistent preference memory.
- **Files**: [agent_service.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/agent_service.py), [dispatcher.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/tools/dispatcher.py), [memory_service.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/memory_service.py)
- **Why This Tech**: Disabling automatic tool execution and validating through `ToolDispatcher` protects the database and enforces candidate isolation (`candidate_id` checks).

### Feature 8: Offline Evaluation Suite
- **Purpose**: Quantify retrieval quality and verify safety guardrails reproducibly.
- **Files**: [evaluation_service.py](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/backend/app/services/evaluation_service.py), [evaluation_dataset.json](file:///c:/Users/priya/OneDrive/Desktop/MatchMind/data/evaluation_dataset.json)
- **Why This Tech**: Offline metrics (`Precision@K`, `Recall@K`, `NDCG@K`) catch regressions before deployment without needing human raters on every code change.
