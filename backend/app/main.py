"""FastAPI application entry point for MatchMind AI."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models.candidate import Candidate
from app.models.job import Job
from app.routers import candidates, chat, evaluation, jobs, search
from app.services.embedding_service import get_embedding_service
from app.services.job_source import CSVJobSource, upsert_jobs
from app.services.llm_service import get_llm_service
from app.utils.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)


def bootstrap_sample_data() -> None:
    """Seed demonstration jobs from data/sample_jobs.csv on first boot and build FAISS index."""
    db = SessionLocal()
    embedding_service = get_embedding_service()
    try:
        job_count = db.query(Job).count()
        csv_path = Path(settings.sample_jobs_csv)
        if job_count == 0 and csv_path.exists():
            logger.info("Seeding demonstration jobs from %s", csv_path)
            source = CSVJobSource.from_file(
                csv_path, default_is_sample=True, source_label="sample_csv"
            )
            parsed_jobs, errors = source.parse_with_errors()
            if errors:
                logger.warning("Sample CSV warnings: %s", errors)
            upsert_jobs(db=db, job_payloads=parsed_jobs, embedding_service=embedding_service)
        else:
            embedding_service.rebuild_faiss_index(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    """Initialize SQLite tables, seed sample jobs if empty, and load FAISS index."""
    if not getattr(app_instance.state, "skip_lifespan_bootstrap", False):
        init_db()
        bootstrap_sample_data()
    logger.info("MatchMind AI backend started cleanly.")
    yield
    logger.info("MatchMind AI backend shutting down.")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Intelligent Job Matching & Recruitment Assistant powered by Sentence Transformers, "
        "FAISS semantic retrieval, multi-signal ranking, and Google Gemini tool calling."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(candidates.router)
app.include_router(jobs.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(evaluation.router)


@app.get("/api/health", tags=["Health"])
def health_check():
    """Report backend readiness, database counts, FAISS index size, and Gemini availability."""
    db = SessionLocal()
    try:
        job_count = db.query(Job).count()
        sample_job_count = db.query(Job).filter(Job.is_sample_data.is_(True)).count()
        candidate_count = db.query(Candidate).count()
    finally:
        db.close()

    embedding_service = get_embedding_service()
    llm_service = get_llm_service()
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "embedding_model": settings.embedding_model,
        "gemini_model": settings.gemini_model,
        "gemini_configured": llm_service.is_available,
        "jobs_total": job_count,
        "sample_jobs_total": sample_job_count,
        "candidates_total": candidate_count,
        "faiss_index_size": embedding_service.index_size,
    }
