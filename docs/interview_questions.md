# MatchMind AI — Technical Interview Questions & Model Answers

Use these questions and answers to practice explaining your architecture and design decisions in interviews for AI engineering or backend software engineering roles.

---

### Q1: Why did you use RAG + semantic search instead of sending all job descriptions directly to Gemini?
**Answer:** Sending all jobs in the prompt does not scale—token costs and latency grow linearly, and LLM attention degrades over huge contexts ("lost in the middle"). Instead, MatchMind AI embeds job descriptions once with `all-MiniLM-L6-v2`, stores them in SQLite + FAISS, retrieves only the top-K relevant jobs in milliseconds, and sends just those grounded records to Gemini for reasoning.

### Q2: How do you avoid regenerating embeddings unnecessarily?
**Answer:** In `EmbeddingService`, we compute a SHA-256 `content_hash` over each job's canonical searchable text (`title`, `company`, `required_skills`, `experience_level`, `location`, `description`). When a job is updated or re-imported via CSV, we compare the new hash to the stored `content_hash`. If only metadata like `date_posted` changed, the cached 384-d vector is reused without running the transformer model.

### Q3: Why did you choose `faiss.IndexFlatIP` instead of `IndexFlatL2`?
**Answer:** Because `SentenceTransformer.encode(..., normalize_embeddings=True)` outputs unit-length (L2-normalized) vectors. For unit vectors, the inner product $A \cdot B$ is mathematically identical to cosine similarity. `IndexFlatIP` directly computes inner products and returns exact cosine similarity scores in $[0, 1]$ without approximate quantization loss (ideal for small-to-medium datasets).

### Q4: Why doesn't semantic similarity alone determine the final job ranking?
**Answer:** Two jobs can have very similar descriptions semantically while differing in seniority (`Senior` vs `Internship`), mandatory tool requirements, or location (`London` vs `Remote`). Our `ranking_service.py` combines 4 explicit, configurable signals—semantic similarity, normalized skills overlap, experience-level compatibility, and location match—so users and recruiters can see *why* a job ranked #1 and what skills are missing.

### Q5: How do you prevent the LLM from hallucinating fake jobs or executing unsafe actions?
**Answer:** Three layers:
1. **Controlled Tool Dispatcher**: `AutomaticFunctionCallingConfig(disable=True)` ensures Gemini cannot run arbitrary Python functions. Every tool request is checked against `APPROVED_TOOL_NAMES` and validated with a Pydantic argument schema (`SearchJobsArgs`, `GetJobDetailsArgs`, etc.).
2. **Candidate Isolation**: Candidate-scoped tools and conversation endpoints verify `active_candidate_id` and return `403 Forbidden` if a user tries to access another candidate's data.
3. **Post-Response Citation Guard**: `detect_hallucinated_job_ids()` extracts any `SAMPLE-XXX` or `JOB-XXX` tokens from Gemini's response and flags any ID not actually returned by a validated tool call during that turn.

### Q6: What happens if the Gemini API key is missing, rate-limited, or down?
**Answer:** MatchMind AI degrades gracefully rather than crashing or faking AI text. Semantic search, keyword search, FAISS indexing, multi-signal ranking, SQLite memory, and offline evaluation continue working locally. For resume parsing and chat, the API explicitly returns `extraction_method="deterministic_fallback"` or `fallback_used=True` with an honest notice explaining that Gemini is unavailable while still surfacing deterministic database results.

### Q7: How did you evaluate retrieval quality, and why use NDCG@K alongside Precision@K and Recall@K?
**Answer:** Precision@K measures how clean the top-K results are, and Recall@K measures how many relevant jobs were found. However, neither distinguishes whether the *best* match was #1 or #5. Using `data/evaluation_dataset.json` with graded relevance (0–3), **NDCG@K** applies logarithmic rank discounting so placing a grade-3 match at Rank #1 scores higher than placing it at Rank #4. Comparing Semantic vs. Keyword baseline on the same queries quantifies the exact lift from dense embeddings.
