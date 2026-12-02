# MatchMind AI — Evaluation Methodology & Report Guide

## 1. Why Evaluate Separately?

In AI engineering, a retrieval or agent system cannot rely on "vibes." MatchMind AI includes a reproducible offline evaluation harness in `backend/app/services/evaluation_service.py` driven by `data/evaluation_dataset.json`.

**Principle**: Every number reported by `/api/evaluation/run` and shown on the Evaluation Dashboard is computed live against the SQLite database—nothing is hardcoded or fabricated.

## 2. What Is Measured?

### A. Retrieval Quality: Semantic Vector Search vs. Keyword Baseline
Evaluated across 6 curated natural-language queries (`RET-01` through `RET-06`) with manually assigned graded relevance (`0 = not relevant`, `1 = somewhat relevant`, `2 = relevant`, `3 = highly relevant`).

- **Precision@K**: Fraction of the top-K retrieved jobs that are relevant (`rel > 0`).
  $$\text{Precision@K} = \frac{|\{\text{retrieved}_{1..K}\} \cap \{\text{relevant}\}|}{K}$$
- **Recall@K**: Fraction of all known relevant jobs found within the top-K results.
  $$\text{Recall@K} = \frac{|\{\text{retrieved}_{1..K}\} \cap \{\text{relevant}\}|}{|\{\text{relevant}\}|}$$
- **NDCG@K (Normalized Discounted Cumulative Gain)**: Measures ranking order quality by rewarding highly relevant jobs (`grade=3`) placed at rank 1–2 more than lower ranks:
  $$\text{DCG@K} = \sum_{i=1}^{K} \frac{2^{\text{rel}_i} - 1}{\log_2(i + 1)}, \qquad \text{NDCG@K} = \frac{\text{DCG@K}}{\text{IDCG@K}}$$

### B. Structured JSON / Pydantic Schema Compliance
Validates both positive and negative test payloads (`STRUCT-01` through `STRUCT-04`) against `StructuredSearchFilter` and `ExtractedResumeProfile` to confirm invalid types or negative years of experience are strictly rejected.

### C. Hallucination Guard Verification
Tests `detect_hallucinated_job_ids()` (`HALLUC-01` through `HALLUC-03`) to verify that:
- Responses citing only `job_id`s returned by backend tools pass cleanly.
- Responses inventing unobserved IDs (such as `SAMPLE-999` or `JOB-FAKE42`) are caught and flagged.

## 3. How to Run Evaluation

- **Via UI**: Open `/evaluation` and click **Re-Run Evaluation**.
- **Via API**:
  ```bash
  curl -X POST http://127.0.0.1:8000/api/evaluation/run
  ```
- **Via Pytest**:
  ```bash
  pytest backend/tests/test_evaluation.py -v
  ```
