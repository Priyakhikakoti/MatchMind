"""Job CRUD, sample seeding, and CSV import endpoints."""

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.job import Job
from app.schemas.job import JobCreate, JobImportResult, JobOut, JobUpdate
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.job_source import CSVJobSource, upsert_jobs

router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


def to_job_out(job: Job) -> JobOut:
    return JobOut(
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


@router.get("", response_model=List[JobOut])
def list_jobs(
    location: Optional[str] = Query(default=None),
    experience_level: Optional[str] = Query(default=None),
    sample_only: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
):
    """List jobs with optional filtering by location, experience level, or sample-data flag."""
    query = db.query(Job)
    if sample_only is not None:
        query = query.filter(Job.is_sample_data == sample_only)
    jobs = query.order_by(Job.job_id.asc()).all()

    filtered = []
    for job in jobs:
        if location and location.strip():
            if location.strip().lower() not in (job.location or "").lower():
                continue
        if experience_level and experience_level.strip():
            if experience_level.strip().lower() not in (job.experience_level or "").lower():
                continue
        filtered.append(to_job_out(job))
    return filtered


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db)):
    """Get a single job description by job_id."""
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return to_job_out(job)


@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Create a new job listing, generate its embedding, and refresh the FAISS index."""
    if payload.job_id:
        existing = db.query(Job).filter(Job.job_id == payload.job_id).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Job '{payload.job_id}' already exists.",
            )

    job = Job(
        job_id=payload.job_id,
        title=payload.title,
        company=payload.company,
        description=payload.description,
        required_skills=payload.required_skills,
        experience_level=payload.experience_level,
        location=payload.location,
        employment_type=payload.employment_type,
        date_posted=payload.date_posted,
        is_sample_data=payload.is_sample_data,
        source=payload.source,
    )
    embedding_service.ensure_job_embedding(job)
    db.add(job)
    db.commit()
    db.refresh(job)
    embedding_service.rebuild_faiss_index(db)
    return to_job_out(job)


@router.put("/{job_id}", response_model=JobOut)
def update_job(
    job_id: str,
    payload: JobUpdate,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Update a job listing. Regenerates its embedding ONLY when searchable text changes."""
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(job, field, value)

    regenerated = embedding_service.ensure_job_embedding(job)
    db.commit()
    db.refresh(job)
    if regenerated:
        embedding_service.rebuild_faiss_index(db)
    return to_job_out(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: str,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Delete a job listing and update the FAISS index."""
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    db.delete(job)
    db.commit()
    embedding_service.rebuild_faiss_index(db)


@router.post("/import-csv", response_model=JobImportResult)
async def import_jobs_csv(
    file: UploadFile = File(...),
    is_sample_data: bool = Query(default=False),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Import or update jobs from an uploaded CSV file."""
    filename = file.filename or "jobs.csv"
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are accepted for job import.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="CSV file exceeds 5 MB limit.",
        )

    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded.",
        ) from exc

    source = CSVJobSource(
        csv_text=csv_text,
        default_is_sample=is_sample_data,
        source_label="csv_upload",
    )
    parsed_jobs, parse_errors = source.parse_with_errors()
    result = upsert_jobs(db=db, job_payloads=parsed_jobs, embedding_service=embedding_service)
    result.errors = parse_errors + result.errors
    return result


@router.post("/seed", response_model=JobImportResult)
def seed_sample_jobs(
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Idempotently load or refresh demonstration jobs from data/sample_jobs.csv."""
    settings = get_settings()
    csv_path = Path(settings.sample_jobs_csv)
    if not csv_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Sample jobs CSV not found at {csv_path}.",
        )
    source = CSVJobSource.from_file(
        csv_path, default_is_sample=True, source_label="sample_csv"
    )
    parsed_jobs, parse_errors = source.parse_with_errors()
    result = upsert_jobs(db=db, job_payloads=parsed_jobs, embedding_service=embedding_service)
    result.errors = parse_errors + result.errors
    return result
