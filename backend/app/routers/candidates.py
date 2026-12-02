"""Candidate profile CRUD and PDF resume parsing endpoints."""

from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.candidate import Candidate
from app.schemas.candidate import (
    CandidateCreate,
    CandidateOut,
    CandidateUpdate,
    ResumeUploadResponse,
)
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.llm_service import LLMService, get_llm_service
from app.services.resume_parser import parse_resume_pdf

router = APIRouter(prefix="/api/candidates", tags=["Candidates"])


def _to_candidate_out(c: Candidate) -> CandidateOut:
    return CandidateOut(
        candidate_id=c.candidate_id,
        full_name=c.full_name,
        email=c.email,
        summary=c.summary,
        skills=c.skills or [],
        programming_languages=c.programming_languages or [],
        education=c.education or [],
        experience=c.experience or [],
        projects=c.projects or [],
        preferred_roles=c.preferred_roles or [],
        location_preferences=c.location_preferences or [],
        years_of_experience=c.years_of_experience,
        experience_level=c.experience_level,
        raw_resume_text=c.raw_resume_text,
        has_embedding=bool(c.embedding),
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.get("", response_model=List[CandidateOut])
def list_candidates(db: Session = Depends(get_db)):
    """List all saved candidate profiles."""
    candidates = db.query(Candidate).order_by(Candidate.updated_at.desc()).all()
    return [_to_candidate_out(c) for c in candidates]


@router.get("/{candidate_id}", response_model=CandidateOut)
def get_candidate(candidate_id: str, db: Session = Depends(get_db)):
    """Retrieve a single candidate profile by candidate_id."""
    candidate = db.query(Candidate).filter(Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail=f"Candidate '{candidate_id}' not found.")
    return _to_candidate_out(candidate)


@router.post("", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
def create_candidate(
    payload: CandidateCreate,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Create a new candidate profile and generate its profile embedding."""
    candidate = Candidate(
        full_name=payload.full_name,
        email=payload.email,
        summary=payload.summary,
        skills=payload.skills,
        programming_languages=payload.programming_languages,
        education=payload.education,
        experience=payload.experience,
        projects=payload.projects,
        preferred_roles=payload.preferred_roles,
        location_preferences=payload.location_preferences,
        years_of_experience=payload.years_of_experience,
        experience_level=payload.experience_level,
        raw_resume_text=payload.raw_resume_text,
    )
    embedding_service.ensure_candidate_embedding(candidate)
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return _to_candidate_out(candidate)


@router.put("/{candidate_id}", response_model=CandidateOut)
def update_candidate(
    candidate_id: str,
    payload: CandidateUpdate,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
):
    """Update a candidate profile and regenerate its embedding only if profile text changed."""
    candidate = db.query(Candidate).filter(Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail=f"Candidate '{candidate_id}' not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(candidate, field, value)

    embedding_service.ensure_candidate_embedding(candidate)
    db.commit()
    db.refresh(candidate)
    return _to_candidate_out(candidate)


@router.delete("/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_candidate(candidate_id: str, db: Session = Depends(get_db)):
    """Delete a candidate profile and its isolated conversations."""
    candidate = db.query(Candidate).filter(Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail=f"Candidate '{candidate_id}' not found.")
    db.delete(candidate)
    db.commit()


@router.post("/upload-resume", response_model=ResumeUploadResponse)
async def upload_resume(
    file: UploadFile = File(...),
    llm_service: LLMService = Depends(get_llm_service),
):
    """
    Upload a PDF resume, validate file type & size, extract text via pypdf,
    and parse structured candidate fields (via Gemini or transparent fallback)
    for user review before saving.
    """
    settings = get_settings()
    filename = file.filename or "resume.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported for resume upload.",
        )

    allowed_types = {"application/pdf", "application/octet-stream", "application/x-pdf"}
    if file.content_type and file.content_type.lower() not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{file.content_type}'. Please upload a valid PDF.",
        )

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(pdf_bytes) > settings.max_resume_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF exceeds maximum allowed size of {settings.max_resume_bytes // (1024 * 1024)} MB.",
        )

    try:
        return parse_resume_pdf(
            filename=filename,
            pdf_bytes=pdf_bytes,
            llm_service=llm_service,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
