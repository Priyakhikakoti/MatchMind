"""
Offline evaluation module for retrieval, ranking, structured JSON validation,
and hallucination guard verification.

Computes reproducible metrics:
- Precision@K
- Recall@K
- NDCG@K (Normalized Discounted Cumulative Gain)
- Keyword baseline vs Semantic retrieval comparison
- Pydantic structured output validation pass rate
- Hallucinated job ID detection pass rate
"""

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.schemas.candidate import ExtractedResumeProfile
from app.schemas.chat import StructuredSearchFilter
from app.schemas.evaluation import (
    EvaluationReport,
    HallucinationGuardResult,
    QueryEvalCaseResult,
    RetrievalMetrics,
    StructuredValidationCaseResult,
)
from app.services.agent_service import detect_hallucinated_job_ids
from app.services.embedding_service import EmbeddingService
from app.services.retrieval_service import keyword_search_jobs, semantic_search_jobs


def compute_precision_at_k(retrieved_ids: List[str], relevant_ids: set, k: int) -> float:
    if k <= 0:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for doc_id in top_k if doc_id in relevant_ids)
    return round(hits / k, 4)


def compute_recall_at_k(retrieved_ids: List[str], relevant_ids: set, k: int) -> float:
    if not relevant_ids:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for doc_id in top_k if doc_id in relevant_ids)
    return round(hits / len(relevant_ids), 4)


def compute_ndcg_at_k(
    retrieved_ids: List[str],
    relevance_grades: Dict[str, int],
    k: int,
) -> float:
    """Compute NDCG@K using graded relevance gains (2^rel - 1) / log2(rank + 1)."""
    if k <= 0 or not relevance_grades:
        return 0.0

    def _dcg(ids: List[str]) -> float:
        total = 0.0
        for idx, doc_id in enumerate(ids[:k], start=1):
            rel = relevance_grades.get(doc_id, 0)
            if rel > 0:
                total += (2**rel - 1) / math.log2(idx + 1)
        return total

    dcg = _dcg(retrieved_ids)
    ideal_order = sorted(
        relevance_grades.keys(),
        key=lambda jid: relevance_grades[jid],
        reverse=True,
    )
    idcg = _dcg(ideal_order)
    if idcg == 0.0:
        return 0.0
    return round(dcg / idcg, 4)


class EvaluationService:
    """Runs reproducible evaluation benchmarks and stores the latest report in memory."""

    def __init__(self):
        self._latest_report: Optional[EvaluationReport] = None

    def get_latest_report(self) -> Optional[EvaluationReport]:
        return self._latest_report

    def run_evaluation(
        self,
        db: Session,
        embedding_service: EmbeddingService,
        dataset_path: Optional[str] = None,
    ) -> EvaluationReport:
        settings = get_settings()
        path = Path(dataset_path or settings.evaluation_dataset_path)
        dataset = json.loads(path.read_text(encoding="utf-8"))

        k = int(dataset.get("k", 5))
        retrieval_cases = dataset.get("retrieval_cases", [])

        case_results: List[QueryEvalCaseResult] = []
        sem_p_sum = sem_r_sum = sem_ndcg_sum = 0.0
        kw_p_sum = kw_r_sum = kw_ndcg_sum = 0.0

        for case in retrieval_cases:
            query = case["query"]
            grades: Dict[str, int] = case["relevance_grades"]
            relevant_set = {jid for jid, g in grades.items() if g > 0}

            sem_hits = semantic_search_jobs(
                db=db, embedding_service=embedding_service, query=query, top_k=k
            )
            kw_hits = keyword_search_jobs(db=db, query=query, top_k=k)

            sem_ids = [job.job_id for job, _, _ in sem_hits]
            kw_ids = [job.job_id for job, _, _ in kw_hits]

            sem_p = compute_precision_at_k(sem_ids, relevant_set, k)
            sem_r = compute_recall_at_k(sem_ids, relevant_set, k)
            sem_n = compute_ndcg_at_k(sem_ids, grades, k)

            kw_p = compute_precision_at_k(kw_ids, relevant_set, k)
            kw_r = compute_recall_at_k(kw_ids, relevant_set, k)
            kw_n = compute_ndcg_at_k(kw_ids, grades, k)

            sem_p_sum += sem_p
            sem_r_sum += sem_r
            sem_ndcg_sum += sem_n
            kw_p_sum += kw_p
            kw_r_sum += kw_r
            kw_ndcg_sum += kw_n

            case_results.append(
                QueryEvalCaseResult(
                    case_id=case["case_id"],
                    query=query,
                    expected_relevant_ids=list(relevant_set),
                    semantic_top_k_ids=sem_ids,
                    keyword_top_k_ids=kw_ids,
                    semantic_precision_at_k=sem_p,
                    semantic_recall_at_k=sem_r,
                    semantic_ndcg_at_k=sem_n,
                    keyword_precision_at_k=kw_p,
                    keyword_recall_at_k=kw_r,
                    keyword_ndcg_at_k=kw_n,
                )
            )

        n = max(1, len(retrieval_cases))
        sem_summary = RetrievalMetrics(
            k=k,
            precision_at_k=round(sem_p_sum / n, 4),
            recall_at_k=round(sem_r_sum / n, 4),
            ndcg_at_k=round(sem_ndcg_sum / n, 4),
        )
        kw_summary = RetrievalMetrics(
            k=k,
            precision_at_k=round(kw_p_sum / n, 4),
            recall_at_k=round(kw_r_sum / n, 4),
            ndcg_at_k=round(kw_ndcg_sum / n, 4),
        )
        delta = {
            "precision_at_k_diff": round(sem_summary.precision_at_k - kw_summary.precision_at_k, 4),
            "recall_at_k_diff": round(sem_summary.recall_at_k - kw_summary.recall_at_k, 4),
            "ndcg_at_k_diff": round(sem_summary.ndcg_at_k - kw_summary.ndcg_at_k, 4),
        }

        # Structured JSON / Pydantic output validation checks
        struct_results: List[StructuredValidationCaseResult] = []
        schema_map = {
            "StructuredSearchFilter": StructuredSearchFilter,
            "ExtractedResumeProfile": ExtractedResumeProfile,
        }
        for sc in dataset.get("structured_validation_cases", []):
            model_cls = schema_map[sc["schema"]]
            expect_valid = bool(sc["expect_valid"])
            try:
                model_cls.model_validate(sc["payload"])
                passed = expect_valid is True
                detail = "Validated successfully against Pydantic schema." if passed else "Expected validation failure, but payload passed."
            except ValidationError as exc:
                passed = expect_valid is False
                detail = (
                    f"Correctly rejected invalid payload ({exc.errors()[0]['msg']})."
                    if passed
                    else f"Unexpected validation failure: {exc.errors()[0]['msg']}"
                )
            struct_results.append(
                StructuredValidationCaseResult(
                    case_id=sc["case_id"],
                    passed=passed,
                    detail=detail,
                )
            )

        struct_pass_rate = (
            round(sum(1 for r in struct_results if r.passed) / len(struct_results), 4)
            if struct_results
            else 1.0
        )

        # Hallucination guard checks
        halluc_results: List[HallucinationGuardResult] = []
        for hc in dataset.get("hallucination_guard_cases", []):
            observed = set(hc["observed_job_ids"])
            invalid = detect_hallucinated_job_ids(hc["response_text"], observed)
            detected = len(invalid) > 0
            expect_detect = bool(hc["expect_hallucination_detected"])
            passed = detected == expect_detect
            halluc_results.append(
                HallucinationGuardResult(
                    case_id=hc["case_id"],
                    description=hc["description"],
                    passed=passed,
                    detected_invalid_ids=invalid,
                    detail=(
                        f"Flagged ungrounded job IDs: {invalid}"
                        if detected
                        else "All cited job IDs matched tool outputs."
                    ),
                )
            )

        halluc_pass_rate = (
            round(sum(1 for r in halluc_results if r.passed) / len(halluc_results), 4)
            if halluc_results
            else 1.0
        )

        report = EvaluationReport(
            run_timestamp=datetime.now(timezone.utc).isoformat(),
            dataset_name=dataset.get("dataset_name", "Evaluation Dataset"),
            total_retrieval_cases=len(retrieval_cases),
            k=k,
            semantic_summary=sem_summary,
            keyword_summary=kw_summary,
            semantic_vs_keyword_delta=delta,
            retrieval_case_results=case_results,
            structured_output_pass_rate=struct_pass_rate,
            structured_validation_results=struct_results,
            hallucination_guard_pass_rate=halluc_pass_rate,
            hallucination_guard_results=halluc_results,
            notes=(
                "Metrics are computed directly against the SQLite sample jobs database using "
                "curated ground-truth relevance grades in data/evaluation_dataset.json."
            ),
        )
        self._latest_report = report
        return report


_evaluation_service_instance: Optional[EvaluationService] = None


def get_evaluation_service() -> EvaluationService:
    global _evaluation_service_instance
    if _evaluation_service_instance is None:
        _evaluation_service_instance = EvaluationService()
    return _evaluation_service_instance
