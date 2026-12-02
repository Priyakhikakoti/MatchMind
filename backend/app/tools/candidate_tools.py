"""Validated candidate profile and candidate-job comparison tools with user isolation."""

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.job import Job
from app.services.embedding_service import EmbeddingService
from app.services.ranking_service import build_candidate_job_comparison


class GetCandidateProfileArgs(BaseModel):
    """Validated arguments for `get_candidate_profile`."""

    candidate_id: str = Field(..., min_length=1, max_length=64)


class CompareCandidateToJobArgs(BaseModel):
    """Validated arguments for `compare_candidate_to_job`."""

    candidate_id: str = Field(..., min_length=1, max_length=64)
    job_id: str = Field(..., min_length=1, max_length=64)


def run_get_candidate_profile(
    db: Session,
    args: GetCandidateProfileArgs,
    active_candidate_id: str,
) -> dict:
    """Return candidate profile only if it matches the active session's candidate_id."""
    if args.candidate_id != active_candidate_id:
        raise PermissionError(
            "Access denied: cannot inspect another candidate's private profile."
        )

    candidate = (
        db.query(Candidate).filter(Candidate.candidate_id == args.candidate_id).first()
    )
    if not candidate:
        return {"error": f"Candidate '{args.candidate_id}' not found."}

    return {
        "candidate_id": candidate.candidate_id,
        "full_name": candidate.full_name,
        "summary": candidate.summary,
        "skills": candidate.skills or [],
        "programming_languages": candidate.programming_languages or [],
        "education": candidate.education or [],
        "experience": candidate.experience or [],
        "projects": candidate.projects or [],
        "preferred_roles": candidate.preferred_roles or [],
        "location_preferences": candidate.location_preferences or [],
        "years_of_experience": candidate.years_of_experience,
        "experience_level": candidate.experience_level,
    }


def run_compare_candidate_to_job(
    db: Session,
    embedding_service: EmbeddingService,
    args: CompareCandidateToJobArgs,
    active_candidate_id: str,
) -> dict:
    """Compare the active candidate to a specific job using deterministic ranking signals."""
    if args.candidate_id != active_candidate_id:
        raise PermissionError(
            "Access denied: cannot compare another candidate's private profile."
        )

    candidate = (
        db.query(Candidate).filter(Candidate.candidate_id == args.candidate_id).first()
    )
    if not candidate:
        return {"error": f"Candidate '{args.candidate_id}' not found."}

    job = db.query(Job).filter(Job.job_id == args.job_id).first()
    if not job:
        return {"error": f"Job '{args.job_id}' does not exist in the database."}

    comparison = build_candidate_job_comparison(
        db=db,
        candidate=candidate,
        job=job,
        embedding_service=embedding_service,
    )
    return {
        "candidate_id": comparison.candidate_id,
        "job_id": comparison.job.job_id,
        "job_title": comparison.job.title,
        "company": comparison.job.company,
        "scores": comparison.breakdown.model_dump(),
        "matched_skills": comparison.matched_skills,
        "missing_skills": comparison.missing_skills,
        "experience_assessment": comparison.experience_assessment,
        "location_assessment": comparison.location_assessment,
        "disclaimer": comparison.disclaimer,
    }
