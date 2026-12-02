"""Evaluation runner and reporting endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.evaluation import EvaluationReport
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.evaluation_service import EvaluationService, get_evaluation_service

router = APIRouter(prefix="/api/evaluation", tags=["Evaluation"])


@router.post("/run", response_model=EvaluationReport)
def run_evaluation(
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    evaluation_service: EvaluationService = Depends(get_evaluation_service),
):
    """Run the offline retrieval, Pydantic schema validation, and hallucination guard evaluation."""
    return evaluation_service.run_evaluation(db=db, embedding_service=embedding_service)


@router.get("/latest", response_model=EvaluationReport)
def get_latest_evaluation(
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    evaluation_service: EvaluationService = Depends(get_evaluation_service),
):
    """Return the latest evaluation report, or compute a fresh report if none exists yet."""
    report = evaluation_service.get_latest_report()
    if report is None:
        report = evaluation_service.run_evaluation(db=db, embedding_service=embedding_service)
    return report
