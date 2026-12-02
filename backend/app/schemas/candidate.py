"""Pydantic schemas for Candidate profiles and LLM resume extraction."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


ExperienceLevel = Literal["Internship", "Entry-Level", "Mid-Level", "Senior", "Lead"]


def _clean_str_list(values: Optional[List[str]]) -> List[str]:
    if not values:
        return []
    seen = set()
    cleaned: List[str] = []
    for item in values:
        val = str(item).strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            cleaned.append(val)
    return cleaned


class CandidateBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=200)
    email: str = Field(default="", max_length=200)
    summary: str = Field(default="", max_length=4000)
    skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    education: List[str] = Field(default_factory=list)
    experience: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)
    preferred_roles: List[str] = Field(default_factory=list)
    location_preferences: List[str] = Field(default_factory=list)
    years_of_experience: float = Field(default=0.0, ge=0.0, le=60.0)
    experience_level: str = Field(default="Entry-Level", max_length=50)
    raw_resume_text: str = Field(default="", max_length=50000)

    @field_validator(
        "skills",
        "programming_languages",
        "education",
        "experience",
        "projects",
        "preferred_roles",
        "location_preferences",
        mode="before",
    )
    @classmethod
    def normalize_lists(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return _clean_str_list(v.split(","))
        return _clean_str_list(v)


class CandidateCreate(CandidateBase):
    """Payload to create a candidate profile."""


class CandidateUpdate(BaseModel):
    """Payload to partially or fully update a candidate profile."""

    full_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    email: Optional[str] = Field(default=None, max_length=200)
    summary: Optional[str] = Field(default=None, max_length=4000)
    skills: Optional[List[str]] = None
    programming_languages: Optional[List[str]] = None
    education: Optional[List[str]] = None
    experience: Optional[List[str]] = None
    projects: Optional[List[str]] = None
    preferred_roles: Optional[List[str]] = None
    location_preferences: Optional[List[str]] = None
    years_of_experience: Optional[float] = Field(default=None, ge=0.0, le=60.0)
    experience_level: Optional[str] = Field(default=None, max_length=50)
    raw_resume_text: Optional[str] = Field(default=None, max_length=50000)


class CandidateOut(CandidateBase):
    """Candidate profile returned by the API."""

    candidate_id: str
    has_embedding: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExtractedResumeProfile(BaseModel):
    """Structured Pydantic schema enforced on LLM resume extraction output."""

    full_name: str = Field(default="Candidate", description="Candidate's full name if found in the resume.")
    email: str = Field(default="", description="Candidate email address if present.")
    summary: str = Field(default="", description="Short 2-3 sentence factual summary grounded in the resume.")
    skills: List[str] = Field(default_factory=list, description="Technical and engineering skills mentioned.")
    programming_languages: List[str] = Field(default_factory=list, description="Programming languages mentioned.")
    education: List[str] = Field(default_factory=list, description="Degrees, universities, and graduation years.")
    experience: List[str] = Field(default_factory=list, description="Work history and internships.")
    projects: List[str] = Field(default_factory=list, description="Notable projects mentioned in the resume.")
    preferred_roles: List[str] = Field(default_factory=list, description="Inferred or stated target engineering roles.")
    location_preferences: List[str] = Field(default_factory=list, description="Stated location or remote preferences.")
    years_of_experience: float = Field(default=0.0, ge=0.0, le=60.0)
    experience_level: str = Field(default="Entry-Level", description="One of Internship, Entry-Level, Mid-Level, Senior, Lead.")


class ResumeUploadResponse(BaseModel):
    """Response returned after parsing an uploaded PDF resume for human review."""

    filename: str
    page_count: int
    raw_text_preview: str
    raw_resume_text: str
    extraction_method: Literal["gemini_structured", "deterministic_fallback"]
    warning: Optional[str] = None
    extracted_profile: ExtractedResumeProfile
