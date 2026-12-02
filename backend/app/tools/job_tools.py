"""Validated job search and job detail lookup tools."""

from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.job import Job
from app.services.embedding_service import EmbeddingService
from app.services.retrieval_service import semantic_search_jobs


class SearchJobsArgs(BaseModel):
    """Validated arguments for `search_jobs`."""

    query: str = Field(..., min_length=1, max_length=500, description="Natural language job search query.")
    location: Optional[str] = Field(default=None, max_length=120, description="Optional city or 'Remote'.")
    experience_level: Optional[str] = Field(
        default=None,
        max_length=64,
        description="Optional experience level: Internship, Entry-Level, Mid-Level, Senior, Lead.",
    )
    top_k: int = Field(default=5, ge=1, le=15)


class GetJobDetailsArgs(BaseModel):
    """Validated arguments for `get_job_details`."""

    job_id: str = Field(..., min_length=1, max_length=64, description="Exact job_id from search results.")


def run_search_jobs(
    db: Session,
    embedding_service: EmbeddingService,
    args: SearchJobsArgs,
) -> dict:
    """Execute semantic job search and return grounded job summaries."""
    hits = semantic_search_jobs(
        db=db,
        embedding_service=embedding_service,
        query=args.query,
        top_k=args.top_k,
        location=args.location,
        experience_level=args.experience_level,
    )
    jobs_payload = [
        {
            "job_id": job.job_id,
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "experience_level": job.experience_level,
            "employment_type": job.employment_type,
            "required_skills": job.required_skills or [],
            "is_sample_data": job.is_sample_data,
            "semantic_similarity": score,
            "description_snippet": job.description[:280],
        }
        for job, score, _ in hits
    ]
    return {
        "query": args.query,
        "filters": {
            "location": args.location,
            "experience_level": args.experience_level,
        },
        "total_found": len(jobs_payload),
        "jobs": jobs_payload,
    }


def run_get_job_details(db: Session, args: GetJobDetailsArgs) -> dict:
    """Fetch complete, factual job details for an existing job_id."""
    job = db.query(Job).filter(Job.job_id == args.job_id).first()
    if not job:
        return {"error": f"Job '{args.job_id}' does not exist in the database."}
    return {
        "job_id": job.job_id,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "experience_level": job.experience_level,
        "employment_type": job.employment_type,
        "date_posted": job.date_posted,
        "required_skills": job.required_skills or [],
        "description": job.description,
        "is_sample_data": job.is_sample_data,
    }
