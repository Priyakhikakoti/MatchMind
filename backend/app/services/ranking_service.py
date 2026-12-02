"""
Multi-signal job ranking and candidate-to-job compatibility analysis.

Combines:
1. Semantic vector similarity (cosine similarity between candidate/query and job embedding)
2. Required skills overlap (exact + alias-normalized overlap ratio)
3. Experience compatibility (numeric years and experience-level alignment)
4. Location preference alignment
"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.job import Job
from app.schemas.job import JobOut
from app.schemas.search import (
    CandidateJobComparison,
    RankedJobItem,
    RankingWeights,
    ScoreBreakdown,
)
from app.services.embedding_service import EmbeddingService
from app.utils.text_utils import (
    compute_skill_overlap,
    cosine_similarity,
    cosine_similarity_to_unit_interval,
)


LEVEL_ORDER = {
    "internship": 0,
    "intern": 0,
    "entry-level": 1,
    "entry": 1,
    "junior": 1,
    "graduate": 1,
    "mid-level": 2,
    "mid": 2,
    "intermediate": 2,
    "senior": 3,
    "lead": 4,
    "staff": 4,
}


def _infer_candidate_level_index(candidate: Candidate) -> int:
    lvl = (candidate.experience_level or "").strip().lower()
    if lvl in LEVEL_ORDER:
        return LEVEL_ORDER[lvl]
    yrs = candidate.years_of_experience or 0.0
    if yrs <= 0.5:
        return 0
    if yrs < 2.0:
        return 1
    if yrs < 5.0:
        return 2
    return 3


def compute_experience_score(candidate: Candidate, job: Job) -> Tuple[float, str]:
    """Compute experience compatibility in [0, 1] and an explanatory note."""
    cand_idx = _infer_candidate_level_index(candidate)
    job_lvl_raw = (job.experience_level or "Mid-Level").strip()
    job_idx = LEVEL_ORDER.get(job_lvl_raw.lower(), 2)

    diff = cand_idx - job_idx
    if diff == 0:
        return 1.0, f"Strong alignment: candidate profile ({candidate.experience_level}, {candidate.years_of_experience:.1f} yrs) matches {job_lvl_raw}."
    if diff == 1:
        return 0.85, f"Slightly above target level ({candidate.experience_level} vs {job_lvl_raw})."
    if diff == -1:
        return 0.65, f"Stretch role: {job_lvl_raw} is one level above candidate's current {candidate.experience_level} profile."
    if diff >= 2:
        return 0.60, f"Candidate ({candidate.experience_level}) may be overqualified for {job_lvl_raw}."
    return 0.30, f"Significant experience gap: role requests {job_lvl_raw} while candidate profile is {candidate.experience_level}."


def compute_location_score(candidate: Candidate, job: Job) -> Tuple[float, str]:
    """Compute location alignment in [0, 1] and an explanatory note."""
    prefs = [p.strip().lower() for p in (candidate.location_preferences or []) if p and p.strip()]
    job_loc = (job.location or "Remote").strip()
    job_loc_lower = job_loc.lower()

    if not prefs:
        return 0.7, f"No location preference saved on profile; job is located in {job_loc}."

    if any(p == job_loc_lower or p in job_loc_lower or job_loc_lower in p for p in prefs):
        return 1.0, f"Exact/direct location match with candidate preference ({job_loc})."

    if "remote" in job_loc_lower:
        return 0.85, f"Job is Remote, which is broadly compatible even though preferences list {', '.join(candidate.location_preferences)}."

    if "remote" in prefs:
        return 0.45, f"Candidate prefers Remote, whereas this role is based in {job_loc}."

    return 0.25, f"Location mismatch: role is in {job_loc}, candidate prefers {', '.join(candidate.location_preferences)}."


def score_candidate_against_job(
    candidate: Candidate,
    job: Job,
    embedding_service: EmbeddingService,
    weights: RankingWeights,
    query_override: Optional[str] = None,
) -> Tuple[ScoreBreakdown, List[str], List[str], str, str]:
    """
    Compute transparent multi-signal relevance scores for one candidate-job pair.
    Returns (breakdown, matched_skills, missing_skills, exp_note, loc_note).
    """
    # Ensure both records have embeddings
    embedding_service.ensure_candidate_embedding(candidate)
    embedding_service.ensure_job_embedding(job)

    if query_override and query_override.strip():
        # Blend candidate profile vector and explicit search query vector (60% query, 40% profile)
        query_vec = embedding_service.encode_text(query_override.strip())
        cand_sim = cosine_similarity(candidate.embedding or [], job.embedding or [])
        query_sim = cosine_similarity(query_vec, job.embedding or [])
        semantic_score = cosine_similarity_to_unit_interval(0.6 * query_sim + 0.4 * cand_sim)
    else:
        semantic_score = cosine_similarity_to_unit_interval(
            cosine_similarity(candidate.embedding or [], job.embedding or [])
        )

    combined_cand_skills = list(candidate.skills or []) + list(candidate.programming_languages or [])
    skills_score, matched_skills, missing_skills = compute_skill_overlap(
        combined_cand_skills, job.required_skills or []
    )
    exp_score, exp_note = compute_experience_score(candidate, job)
    loc_score, loc_note = compute_location_score(candidate, job)

    norm_w = weights.normalized()
    final_score = (
        norm_w.semantic_weight * semantic_score
        + norm_w.skills_weight * skills_score
        + norm_w.experience_weight * exp_score
        + norm_w.location_weight * loc_score
    )

    breakdown = ScoreBreakdown(
        semantic_score=round(semantic_score, 4),
        skills_overlap_score=round(skills_score, 4),
        experience_score=round(exp_score, 4),
        location_score=round(loc_score, 4),
        final_score=round(final_score, 4),
    )
    return breakdown, matched_skills, missing_skills, exp_note, loc_note


def rank_jobs_for_candidate(
    db: Session,
    candidate: Candidate,
    embedding_service: EmbeddingService,
    weights: RankingWeights,
    top_k: int = 10,
    query: Optional[str] = None,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
) -> List[RankedJobItem]:
    """Rank all matching jobs for a candidate with transparent scoring signals."""
    jobs = db.query(Job).all()
    scored_items = []

    for job in jobs:
        if location and location.strip():
            if location.strip().lower() not in (job.location or "").lower():
                continue
        if experience_level and experience_level.strip():
            if experience_level.strip().lower() not in (job.experience_level or "").lower():
                continue

        breakdown, matched, missing, exp_note, loc_note = score_candidate_against_job(
            candidate=candidate,
            job=job,
            embedding_service=embedding_service,
            weights=weights,
            query_override=query,
        )

        matched_text = ", ".join(matched) if matched else "None directly matched"
        missing_text = ", ".join(missing) if missing else "None"
        explanation = (
            f"Semantic similarity: {breakdown.semantic_score:.2f}; "
            f"Matched skills: {matched_text}; "
            f"Missing skills: {missing_text}. {exp_note}"
        )

        scored_items.append(
            (
                breakdown.final_score,
                job,
                breakdown,
                matched,
                missing,
                explanation,
            )
        )

    db.commit()  # Persist any newly generated candidate/job embeddings
    scored_items.sort(key=lambda item: item[0], reverse=True)

    ranked_results: List[RankedJobItem] = []
    for idx, (_, job, breakdown, matched, missing, explanation) in enumerate(scored_items[:top_k], start=1):
        job_out = JobOut(
            job_id=job.job_id,
            title=job.title,
            company=job.company,
            description=job.description,
            required_skills=job.required_skills or [],
            experience_level=job.experience_level,
            location=job.location,
            employment_type=job.employment_type,
            date_posted=job.date_posted,
            is_sample_data=job.is_sample_data,
            source=job.source,
            has_embedding=bool(job.embedding),
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
        ranked_results.append(
            RankedJobItem(
                rank=idx,
                job=job_out,
                breakdown=breakdown,
                matched_skills=matched,
                missing_skills=missing,
                explanation_summary=explanation,
            )
        )

    return ranked_results


def build_candidate_job_comparison(
    db: Session,
    candidate: Candidate,
    job: Job,
    embedding_service: EmbeddingService,
    weights: Optional[RankingWeights] = None,
) -> CandidateJobComparison:
    """Produce a detailed, deterministic candidate-vs-job comparison."""
    use_weights = weights or RankingWeights()
    breakdown, matched, missing, exp_note, loc_note = score_candidate_against_job(
        candidate=candidate,
        job=job,
        embedding_service=embedding_service,
        weights=use_weights,
    )
    db.commit()

    job_out = JobOut(
        job_id=job.job_id,
        title=job.title,
        company=job.company,
        description=job.description,
        required_skills=job.required_skills or [],
        experience_level=job.experience_level,
        location=job.location,
        employment_type=job.employment_type,
        date_posted=job.date_posted,
        is_sample_data=job.is_sample_data,
        source=job.source,
        has_embedding=bool(job.embedding),
        created_at=job.created_at,
        updated_at=job.updated_at,
    )

    return CandidateJobComparison(
        candidate_id=candidate.candidate_id,
        candidate_name=candidate.full_name,
        job=job_out,
        breakdown=breakdown,
        matched_skills=matched,
        missing_skills=missing,
        experience_assessment=exp_note,
        location_assessment=loc_note,
        llm_explanation=None,
        llm_available=False,
    )
