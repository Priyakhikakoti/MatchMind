"""
Local embedding generation and FAISS vector index service.

Uses `sentence-transformers/all-MiniLM-L6-v2` (384-dimensional normalized vectors)
and FAISS `IndexFlatIP` (inner product over L2-normalized vectors == cosine similarity).
Includes content-hash checks so embeddings are only regenerated when text actually changes.
"""

import logging
import threading
from typing import List, Optional, Tuple

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.candidate import Candidate
from app.models.job import Job
from app.utils.text_utils import compute_text_hash

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Manages local SentenceTransformer encoding and an in-memory FAISS vector index."""

    def __init__(self, model_name: Optional[str] = None):
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self.dimension = settings.embedding_dimension
        self._model: Optional[SentenceTransformer] = None
        self._model_lock = threading.Lock()

        # In-memory FAISS index synced with SQLite Job records
        self._index_lock = threading.Lock()
        self._faiss_index: Optional[faiss.IndexFlatIP] = None
        self._indexed_job_ids: List[str] = []

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    logger.info("Loading SentenceTransformer model: %s", self.model_name)
                    self._model = SentenceTransformer(self.model_name)
        return self._model

    def encode_text(self, text: str) -> List[float]:
        """Encode a single text string into an L2-normalized embedding vector."""
        return self.encode_texts([text])[0]

    def encode_texts(self, texts: List[str]) -> List[List[float]]:
        """Batch-encode text strings into L2-normalized 384-d float lists."""
        if not texts:
            return []
        model = self._get_model()
        embeddings = model.encode(
            texts,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [vec.astype(np.float32).tolist() for vec in embeddings]

    def ensure_job_embedding(self, job: Job, force: bool = False) -> bool:
        """
        Ensure a job has an up-to-date embedding.
        Returns True if a new embedding was generated, False if cached embedding was reused.
        """
        searchable = job.build_searchable_text()
        new_hash = compute_text_hash(searchable)
        if not force and job.embedding and job.content_hash == new_hash:
            return False

        job.embedding = self.encode_text(searchable)
        job.content_hash = new_hash
        return True

    def ensure_candidate_embedding(self, candidate: Candidate, force: bool = False) -> bool:
        """
        Ensure a candidate profile has an up-to-date embedding.
        Returns True if a new embedding was generated, False if cached embedding was reused.
        """
        searchable = candidate.build_searchable_text()
        new_hash = compute_text_hash(searchable)
        if not force and candidate.embedding and candidate.content_hash == new_hash:
            return False

        candidate.embedding = self.encode_text(searchable)
        candidate.content_hash = new_hash
        return True

    def rebuild_faiss_index(self, db: Session) -> int:
        """
        Load all job embeddings from SQLite into a fresh FAISS IndexFlatIP.
        Missing embeddings are generated on the fly and persisted once.
        """
        jobs = db.query(Job).order_by(Job.job_id.asc()).all()
        missing_jobs = [j for j in jobs if not j.embedding]
        if missing_jobs:
            texts = [j.build_searchable_text() for j in missing_jobs]
            vectors = self.encode_texts(texts)
            for job, vec in zip(missing_jobs, vectors):
                job.embedding = vec
                job.content_hash = compute_text_hash(job.build_searchable_text())
            db.commit()

        valid_jobs = [j for j in jobs if j.embedding]
        with self._index_lock:
            index = faiss.IndexFlatIP(self.dimension)
            if valid_jobs:
                matrix = np.asarray([j.embedding for j in valid_jobs], dtype=np.float32)
                # Ensure vectors are L2-normalized so inner product equals cosine similarity
                faiss.normalize_L2(matrix)
                index.add(matrix)
            self._faiss_index = index
            self._indexed_job_ids = [j.job_id for j in valid_jobs]

        logger.info("FAISS index rebuilt with %d job vectors.", len(self._indexed_job_ids))
        return len(self._indexed_job_ids)

    def sync_missing_and_rebuild(self, db: Session, force_all: bool = False) -> dict:
        """
        Check all jobs and candidates; regenerate embeddings only for changed/missing records
        (unless force_all=True), then refresh the FAISS index.
        """
        jobs = db.query(Job).all()
        candidates = db.query(Candidate).all()

        jobs_to_encode = []
        skipped_jobs = 0
        for job in jobs:
            new_hash = compute_text_hash(job.build_searchable_text())
            if force_all or not job.embedding or job.content_hash != new_hash:
                jobs_to_encode.append((job, new_hash))
            else:
                skipped_jobs += 1

        if jobs_to_encode:
            vectors = self.encode_texts([j.build_searchable_text() for j, _ in jobs_to_encode])
            for (job, new_hash), vec in zip(jobs_to_encode, vectors):
                job.embedding = vec
                job.content_hash = new_hash

        cands_to_encode = []
        for cand in candidates:
            new_hash = compute_text_hash(cand.build_searchable_text())
            if force_all or not cand.embedding or cand.content_hash != new_hash:
                cands_to_encode.append((cand, new_hash))

        if cands_to_encode:
            vectors = self.encode_texts([c.build_searchable_text() for c, _ in cands_to_encode])
            for (cand, new_hash), vec in zip(cands_to_encode, vectors):
                cand.embedding = vec
                cand.content_hash = new_hash

        db.commit()
        index_size = self.rebuild_faiss_index(db)

        return {
            "total_jobs": len(jobs),
            "regenerated_jobs": len(jobs_to_encode),
            "skipped_unchanged_jobs": skipped_jobs,
            "total_candidates": len(candidates),
            "regenerated_candidates": len(cands_to_encode),
            "faiss_index_size": index_size,
        }

    def search_index(self, query_vector: List[float], top_k: int = 25) -> List[Tuple[str, float]]:
        """Query the in-memory FAISS index and return (job_id, cosine_similarity) pairs."""
        with self._index_lock:
            if self._faiss_index is None or self._faiss_index.ntotal == 0:
                return []

            k = min(top_k, self._faiss_index.ntotal)
            query_np = np.asarray([query_vector], dtype=np.float32)
            faiss.normalize_L2(query_np)
            scores, indices = self._faiss_index.search(query_np, k)

            results: List[Tuple[str, float]] = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self._indexed_job_ids):
                    continue
                clipped = max(0.0, min(1.0, float(score)))
                results.append((self._indexed_job_ids[idx], round(clipped, 4)))
            return results

    @property
    def index_size(self) -> int:
        with self._index_lock:
            return len(self._indexed_job_ids)


_embedding_service_instance: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """Return the singleton EmbeddingService instance."""
    global _embedding_service_instance
    if _embedding_service_instance is None:
        _embedding_service_instance = EmbeddingService()
    return _embedding_service_instance
