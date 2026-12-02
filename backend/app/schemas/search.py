"""Pydantic schemas for semantic search, keyword baseline, ranking, and match comparison."""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.job import JobOut


RELEVANCE_DISCLAIMER = (
    "Relevance scores reflect semantic similarity and configurable heuristic signals "
    "(skills overlap, experience fit, and location alignment). They are not hiring probabilities."
)


class RankingWeights(BaseModel):
    """Configurable weights for multi-signal job ranking."""

    semantic_weight: float = Field(default=0.45, ge=0.0, le=1.0)
    skills_weight: float = Field(default=0.30, ge=0.0, le=1.0)
    experience_weight: float = Field(default=0.15, ge=0.0, le=1.0)
    location_weight: float = Field(default=0.10, ge=0.0, le=1.0)

    def normalized(self) -> "RankingWeights":
        total = self.semantic_weight + self.skills_weight + self.experience_weight + self.location_weight
        if total <= 0:
            return RankingWeights()
        return RankingWeights(
            semantic_weight=round(self.semantic_weight / total, 4),
            skills_weight=round(self.skills_weight / total, 4),
            experience_weight=round(self.experience_weight / total, 4),
            location_weight=round(self.location_weight / total, 4),
        )


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=10, ge=1, le=50)
    location: Optional[str] = Field(default=None, max_length=120)
    experience_level: Optional[str] = Field(default=None, max_length=64)
    candidate_id: Optional[str] = Field(default=None, max_length=64)


class SearchResultItem(BaseModel):
    job: JobOut
    score: float = Field(..., description="Similarity or keyword relevance score in [0, 1].")
    rank: int
    matched_terms: List[str] = Field(default_factory=list)


class SearchResponse(BaseModel):
    query: str
    mode: str
    total_results: int
    results: List[SearchResultItem]
    disclaimer: str = RELEVANCE_DISCLAIMER


class SearchComparisonResponse(BaseModel):
    query: str
    semantic_results: List[SearchResultItem]
    keyword_results: List[SearchResultItem]
    explanation: str


class RankJobsRequest(BaseModel):
    candidate_id: str = Field(..., min_length=1, max_length=64)
    query: Optional[str] = Field(default=None, max_length=1000)
    top_k: int = Field(default=10, ge=1, le=50)
    location: Optional[str] = Field(default=None, max_length=120)
    experience_level: Optional[str] = Field(default=None, max_length=64)
    weights: RankingWeights = Field(default_factory=RankingWeights)


class ScoreBreakdown(BaseModel):
    semantic_score: float
    skills_overlap_score: float
    experience_score: float
    location_score: float
    final_score: float


class RankedJobItem(BaseModel):
    rank: int
    job: JobOut
    breakdown: ScoreBreakdown
    matched_skills: List[str]
    missing_skills: List[str]
    explanation_summary: str


class RankJobsResponse(BaseModel):
    candidate_id: str
    candidate_name: str
    weights_used: RankingWeights
    total_results: int
    results: List[RankedJobItem]
    disclaimer: str = RELEVANCE_DISCLAIMER


class CandidateJobComparison(BaseModel):
    candidate_id: str
    candidate_name: str
    job: JobOut
    breakdown: ScoreBreakdown
    matched_skills: List[str]
    missing_skills: List[str]
    experience_assessment: str
    location_assessment: str
    llm_explanation: Optional[str] = None
    llm_available: bool = False
    disclaimer: str = RELEVANCE_DISCLAIMER


class EmbeddingRebuildResponse(BaseModel):
    total_jobs: int
    regenerated_jobs: int
    skipped_unchanged_jobs: int
    total_candidates: int
    regenerated_candidates: int
    faiss_index_size: int
