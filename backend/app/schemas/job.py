"""Pydantic schemas for Job CRUD and CSV import."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class JobBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    company: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=10, max_length=15000)
    required_skills: List[str] = Field(default_factory=list)
    experience_level: str = Field(default="Mid-Level", max_length=64)
    location: str = Field(default="Remote", max_length=120)
    employment_type: str = Field(default="Full-time", max_length=64)
    date_posted: str = Field(default="", max_length=32)
    is_sample_data: bool = Field(default=False)
    source: str = Field(default="manual", max_length=64)

    @field_validator("required_skills", mode="before")
    @classmethod
    def normalize_skills(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [s.strip() for s in v.replace(";", ",").split(",") if s.strip()]
        return [str(s).strip() for s in v if str(s).strip()]


class JobCreate(JobBase):
    """Payload to create a new job listing."""

    job_id: Optional[str] = Field(default=None, max_length=64)


class JobUpdate(BaseModel):
    """Payload to update an existing job listing."""

    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    company: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, min_length=10, max_length=15000)
    required_skills: Optional[List[str]] = None
    experience_level: Optional[str] = Field(default=None, max_length=64)
    location: Optional[str] = Field(default=None, max_length=120)
    employment_type: Optional[str] = Field(default=None, max_length=64)
    date_posted: Optional[str] = Field(default=None, max_length=32)
    is_sample_data: Optional[bool] = None


class JobOut(JobBase):
    """Job record returned by the API."""

    job_id: str
    has_embedding: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobImportResult(BaseModel):
    """Summary of a CSV job import or sample seed operation."""

    imported_count: int
    updated_count: int
    skipped_count: int
    embeddings_generated: int
    errors: List[str] = Field(default_factory=list)
