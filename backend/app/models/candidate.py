"""Candidate SQLAlchemy model."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Candidate(Base):
    """Stores structured candidate profile details, optional resume text, and cached profile embedding."""

    __tablename__ = "candidates"

    candidate_id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"cand-{uuid4().hex[:10]}"
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Structured lists stored as JSON arrays for clean SQLite portability
    skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    programming_languages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    education: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    experience: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    projects: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_roles: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    location_preferences: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    years_of_experience: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    experience_level: Mapped[str] = mapped_column(String(50), default="Entry-Level", nullable=False)
    raw_resume_text: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Cached embedding vector (384-dim float list) and hash to avoid unnecessary recomputation
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    conversations = relationship(
        "Conversation",
        back_populates="candidate",
        cascade="all, delete-orphan",
    )

    def build_searchable_text(self) -> str:
        """Build a rich text representation of the candidate for embedding generation."""
        parts = [
            f"Candidate: {self.full_name}",
            f"Experience Level: {self.experience_level} ({self.years_of_experience} years)",
            f"Summary: {self.summary}" if self.summary else "",
            f"Preferred Roles: {', '.join(self.preferred_roles)}" if self.preferred_roles else "",
            f"Skills: {', '.join(self.skills)}" if self.skills else "",
            f"Programming Languages: {', '.join(self.programming_languages)}" if self.programming_languages else "",
            f"Location Preferences: {', '.join(self.location_preferences)}" if self.location_preferences else "",
        ]
        if self.experience:
            parts.append("Experience: " + " | ".join(str(e) for e in self.experience))
        if self.projects:
            parts.append("Projects: " + " | ".join(str(p) for p in self.projects))
        if self.education:
            parts.append("Education: " + " | ".join(str(ed) for ed in self.education))
        return "\n".join(p for p in parts if p)
