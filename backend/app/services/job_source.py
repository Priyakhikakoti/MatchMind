"""
Extensible job data source abstraction and CSV/seed importer.

Designing behind a JobSource interface makes it straightforward to add
an external job board API (e.g., Greenhouse, Lever, or custom partner feed)
without changing downstream search, embedding, or ranking code.
"""

import csv
import io
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.job import Job
from app.schemas.job import JobCreate, JobImportResult
from app.utils.text_utils import compute_text_hash, parse_semicolon_or_comma_list

logger = logging.getLogger(__name__)


class JobSource(ABC):
    """Abstract base class for pluggable job ingestion sources."""

    @abstractmethod
    def fetch_jobs(self) -> List[JobCreate]:
        """Return normalized JobCreate records from this data source."""


class CSVJobSource(JobSource):
    """Reads job records from a CSV file or CSV text stream."""

    def __init__(self, csv_text: str, default_is_sample: bool = False, source_label: str = "csv_import"):
        self.csv_text = csv_text
        self.default_is_sample = default_is_sample
        self.source_label = source_label

    @classmethod
    def from_file(cls, path: Path, default_is_sample: bool = False, source_label: str = "sample_csv") -> "CSVJobSource":
        content = path.read_text(encoding="utf-8")
        return cls(csv_text=content, default_is_sample=default_is_sample, source_label=source_label)

    def fetch_jobs(self) -> List[JobCreate]:
        jobs, errors = self.parse_with_errors()
        if errors:
            logger.warning("CSV parsing encountered %d row errors: %s", len(errors), errors[:3])
        return jobs

    def parse_with_errors(self) -> Tuple[List[JobCreate], List[str]]:
        reader = csv.DictReader(io.StringIO(self.csv_text))
        parsed: List[JobCreate] = []
        errors: List[str] = []

        if not reader.fieldnames:
            return [], ["CSV file is empty or missing a header row."]

        for idx, row in enumerate(reader, start=2):
            try:
                title = (row.get("title") or "").strip()
                company = (row.get("company") or "").strip()
                description = (row.get("description") or "").strip()
                if not title or not company or not description:
                    errors.append(f"Row {idx}: missing required title, company, or description.")
                    continue

                raw_sample = str(row.get("is_sample_data", "")).strip().lower()
                is_sample = (
                    raw_sample in {"true", "1", "yes"}
                    if raw_sample
                    else self.default_is_sample
                )

                job = JobCreate(
                    job_id=(row.get("job_id") or "").strip() or None,
                    title=title,
                    company=company,
                    description=description,
                    required_skills=parse_semicolon_or_comma_list(row.get("required_skills") or ""),
                    experience_level=(row.get("experience_level") or "Mid-Level").strip(),
                    location=(row.get("location") or "Remote").strip(),
                    employment_type=(row.get("employment_type") or "Full-time").strip(),
                    date_posted=(row.get("date_posted") or "").strip(),
                    is_sample_data=is_sample,
                    source=self.source_label,
                )
                parsed.append(job)
            except Exception as exc:
                errors.append(f"Row {idx}: {exc}")

        return parsed, errors


def upsert_jobs(
    db: Session,
    job_payloads: List[JobCreate],
    embedding_service=None,
) -> JobImportResult:
    """
    Insert or update jobs in SQLite.
    Only regenerates an embedding when a job is new or its searchable text hash changed.
    """
    imported = 0
    updated = 0
    skipped = 0
    errors: List[str] = []
    jobs_needing_embeddings: List[Job] = []

    existing_by_id: Dict[str, Job] = {
        j.job_id: j for j in db.query(Job).all()
    }

    for payload in job_payloads:
        try:
            if payload.job_id and payload.job_id in existing_by_id:
                job = existing_by_id[payload.job_id]
                old_hash = job.content_hash
                job.title = payload.title
                job.company = payload.company
                job.description = payload.description
                job.required_skills = payload.required_skills
                job.experience_level = payload.experience_level
                job.location = payload.location
                job.employment_type = payload.employment_type
                job.date_posted = payload.date_posted
                job.is_sample_data = payload.is_sample_data
                job.source = payload.source

                new_hash = compute_text_hash(job.build_searchable_text())
                if new_hash != old_hash or not job.embedding:
                    job.content_hash = new_hash
                    jobs_needing_embeddings.append(job)
                    updated += 1
                else:
                    skipped += 1
            else:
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
                job.content_hash = compute_text_hash(job.build_searchable_text())
                db.add(job)
                db.flush()
                existing_by_id[job.job_id] = job
                jobs_needing_embeddings.append(job)
                imported += 1
        except Exception as exc:
            errors.append(f"Job '{payload.title}': {exc}")

    embeddings_generated = 0
    if embedding_service is not None and jobs_needing_embeddings:
        texts = [j.build_searchable_text() for j in jobs_needing_embeddings]
        vectors = embedding_service.encode_texts(texts)
        for job, vec in zip(jobs_needing_embeddings, vectors):
            job.embedding = vec
            embeddings_generated += 1

    db.commit()

    if embedding_service is not None and embeddings_generated > 0:
        embedding_service.rebuild_faiss_index(db)

    return JobImportResult(
        imported_count=imported,
        updated_count=updated,
        skipped_count=skipped,
        embeddings_generated=embeddings_generated,
        errors=errors,
    )
