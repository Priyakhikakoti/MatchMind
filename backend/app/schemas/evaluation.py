"""Pydantic schemas for offline retrieval, ranking, JSON validation, and hallucination evaluation."""

from typing import Dict, List

from pydantic import BaseModel, Field


class RetrievalMetrics(BaseModel):
    k: int
    precision_at_k: float
    recall_at_k: float
    ndcg_at_k: float


class QueryEvalCaseResult(BaseModel):
    case_id: str
    query: str
    expected_relevant_ids: List[str]
    semantic_top_k_ids: List[str]
    keyword_top_k_ids: List[str]
    semantic_precision_at_k: float
    semantic_recall_at_k: float
    semantic_ndcg_at_k: float
    keyword_precision_at_k: float
    keyword_recall_at_k: float
    keyword_ndcg_at_k: float


class StructuredValidationCaseResult(BaseModel):
    case_id: str
    passed: bool
    detail: str


class HallucinationGuardResult(BaseModel):
    case_id: str
    description: str
    passed: bool
    detected_invalid_ids: List[str] = Field(default_factory=list)
    detail: str


class EvaluationReport(BaseModel):
    run_timestamp: str
    dataset_name: str
    total_retrieval_cases: int
    k: int
    semantic_summary: RetrievalMetrics
    keyword_summary: RetrievalMetrics
    semantic_vs_keyword_delta: Dict[str, float]
    retrieval_case_results: List[QueryEvalCaseResult]
    structured_output_pass_rate: float
    structured_validation_results: List[StructuredValidationCaseResult]
    hallucination_guard_pass_rate: float
    hallucination_guard_results: List[HallucinationGuardResult]
    notes: str
