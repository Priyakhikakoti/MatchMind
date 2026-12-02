"""Semantic search, keyword baseline comparison, multi-signal ranking, and embedding endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.candidate import Candidate
from app.models.job import Job
from app.routers.jobs import to_job_out
from app.schemas.search import (
    CandidateJobComparison,
    EmbeddingRebuildResponse,
    RankJobsRequest,
    RankJobsResponse,
    SearchComparisonResponse,
    SearchResponse,
    SearchResultItem,
    SemanticSearchRequest,
)
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.llm_service import LLMService, LLMUnavailableError, get_llm_service
from app.services.ranking_service import (
    build_candidate_job_comparison,
    rank_jobs_for_candidate,
)
from app.services.retrieval_service import keyword_search_jobs, semantic_search_jobs

router = APIRouter(prefix="/api/search", tags=["Search & Ranking"])


@router.post("/semantic", response_model=SearchResponse)
def semantic_search(
    payload: SemanticSearchRequest,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Search jobs by meaning using SentenceTransformer embeddings and FAISS cosine similarity."""
    hits = semantic_search_jobs(
        db=db,
        embedding_service=embedding_service,
        query=payload.query,
        top_k=payload.top_k,
        location=payload.location,
        experience_level=payload.experience_level,
    )
    items = [
        SearchResultItem(
            job=to_job_out(job),
            score=score,
            rank=idx,
            matched_terms=terms,
        )
        for idx, (job, score, terms) in enumerate(hits, start=1)
    ]
    return SearchResponse(
        query=payload.query,
        mode="semantic",
        total_results=len(items),
        results=items,
    )


@router.post("/keyword", response_model=SearchResponse)
def keyword_search(
    payload: SemanticSearchRequest,
    db: Session = Depends(get_db),
):
    """Baseline lexical keyword search for comparison against semantic retrieval."""
    hits = keyword_search_jobs(
        db=db,
        query=payload.query,
        top_k=payload.top_k,
        location=payload.location,
        experience_level=payload.experience_level,
    )
    items = [
        SearchResultItem(
            job=to_job_out(job),
            score=score,
            rank=idx,
            matched_terms=terms,
        )
        for idx, (job, score, terms) in enumerate(hits, start=1)
    ]
    return SearchResponse(
        query=payload.query,
        mode="keyword",
        total_results=len(items),
        results=items,
    )


@router.post("/compare", response_model=SearchComparisonResponse)
def compare_semantic_vs_keyword(
    payload: SemanticSearchRequest,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Run semantic search and keyword baseline side-by-side on the same query."""
    sem_hits = semantic_search_jobs(
        db=db,
        embedding_service=embedding_service,
        query=payload.query,
        top_k=payload.top_k,
        location=payload.location,
        experience_level=payload.experience_level,
    )
    kw_hits = keyword_search_jobs(
        db=db,
        query=payload.query,
        top_k=payload.top_k,
        location=payload.location,
        experience_level=payload.experience_level,
    )

    sem_items = [
        SearchResultItem(job=to_job_out(j), score=s, rank=i, matched_terms=t)
        for i, (j, s, t) in enumerate(sem_hits, start=1)
    ]
    kw_items = [
        SearchResultItem(job=to_job_out(j), score=s, rank=i, matched_terms=t)
        for i, (j, s, t) in enumerate(kw_hits, start=1)
    ]

    explanation = (
        "Semantic search encodes your query into a 384-dimensional dense vector and retrieves jobs "
        "by cosine similarity, capturing synonyms and related concepts even when exact keywords are absent. "
        "Keyword search only matches exact overlapping tokens."
    )
    return SearchComparisonResponse(
        query=payload.query,
        semantic_results=sem_items,
        keyword_results=kw_items,
        explanation=explanation,
    )


@router.post("/rank", response_model=RankJobsResponse)
def rank_jobs(
    payload: RankJobsRequest,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Rank jobs for a specific candidate using configurable multi-signal weights."""
    candidate = (
        db.query(Candidate)
        .filter(Candidate.candidate_id == payload.candidate_id)
        .first()
    )
    if not candidate:
        raise HTTPException(
            status_code=404,
            detail=f"Candidate '{payload.candidate_id}' not found.",
        )

    ranked = rank_jobs_for_candidate(
        db=db,
        candidate=candidate,
        embedding_service=embedding_service,
        weights=payload.weights,
        top_k=payload.top_k,
        query=payload.query,
        location=payload.location,
        experience_level=payload.experience_level,
    )
    return RankJobsResponse(
        candidate_id=candidate.candidate_id,
        candidate_name=candidate.full_name,
        weights_used=payload.weights.normalized(),
        total_results=len(ranked),
        results=ranked,
    )


@router.get("/compare-candidate/{candidate_id}/{job_id}", response_model=CandidateJobComparison)
def compare_candidate_and_job(
    candidate_id: str,
    job_id: str,
    include_llm_explanation: bool = Query(default=True),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_service: LLMService = Depends(get_llm_service),
):
    """
    Compare a candidate profile against a specific job, returning deterministic score breakdowns,
    matched/missing skills, and an optional grounded Gemini explanation.
    """
    candidate = db.query(Candidate).filter(Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail=f"Candidate '{candidate_id}' not found.")
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    comparison = build_candidate_job_comparison(
        db=db,
        candidate=candidate,
        job=job,
        embedding_service=embedding_service,
    )

    if include_llm_explanation and llm_service.is_available:
        prompt = (
            f"Candidate: {candidate.full_name} ({candidate.experience_level}, {candidate.years_of_experience} yrs)\n"
            f"Candidate Skills: {candidate.skills + candidate.programming_languages}\n"
            f"Candidate Summary: {candidate.summary}\n\n"
            f"Target Job ({job.job_id}): {job.title} at {job.company} ({job.location}, {job.experience_level})\n"
            f"Job Required Skills: {job.required_skills}\n"
            f"Job Description: {job.description}\n\n"
            f"Computed Scores: {comparison.breakdown.model_dump()}\n"
            f"Matched Skills: {comparison.matched_skills}\n"
            f"Missing Skills: {comparison.missing_skills}\n\n"
            "Write a concise, honest 3-4 sentence explanation of why this role matches, "
            "what skills or experience are missing, and one practical preparation tip. "
            "Do not invent any facts or claim guaranteed hiring odds."
        )
        try:
            comparison.llm_explanation = llm_service.generate_text(
                prompt=prompt,
                system_instruction="You are a grounded recruitment advisor. Cite only facts from the provided data.",
            )
            comparison.llm_available = True
        except LLMUnavailableError as exc:
            comparison.llm_explanation = f"Gemini explanation unavailable ({exc})."
            comparison.llm_available = False

    return comparison


@router.post("/embeddings/rebuild", response_model=EmbeddingRebuildResponse)
def rebuild_embeddings(
    force_all: bool = Query(default=False),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """
    Sync embeddings for any jobs or candidates whose text changed (or all if force_all=true),
    and rebuild the FAISS vector index.
    """
    stats = embedding_service.sync_missing_and_rebuild(db=db, force_all=force_all)
    return EmbeddingRebuildResponse(**stats)
