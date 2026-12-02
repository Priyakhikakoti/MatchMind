"""Job SQLAlchemy model."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Job(Base):
    """Stores job descriptions, sample-data labeling, and cached embeddings."""

    __tablename__ = "jobs"

    job_id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"JOB-{uuid4().hex[:8].upper()}"
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    experience_level: Mapped[str] = mapped_column(String(64), default="Mid-Level", nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(120), default="Remote", nullable=False, index=True)
    employment_type: Mapped[str] = mapped_column(String(64), default="Full-time", nullable=False)
    date_posted: Mapped[str] = mapped_column(String(32), default="", nullable=False)

    # Transparency & extensibility fields
    is_sample_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)

    # Cached embedding and content hash so embeddings regenerate only when content changes
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    def build_searchable_text(self) -> str:
        """Build the canonical job text used to compute embeddings and content hashes."""
        skills_str = ", ".join(self.required_skills or [])
        return (
            f"Job Title: {self.title}\n"
            f"Company: {self.company}\n"
            f"Experience Level: {self.experience_level}\n"
            f"Location: {self.location} ({self.employment_type})\n"
            f"Required Skills: {skills_str}\n"
            f"Description: {self.description}"
        )
