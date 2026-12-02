"""Pytest fixtures for MatchMind AI backend tests."""

import hashlib
import math
import sys
from pathlib import Path
from typing import List

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend/ is on sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.embedding_service import EmbeddingService, get_embedding_service  # noqa: E402
from app.services.job_source import CSVJobSource, upsert_jobs  # noqa: E402
from app.services.llm_service import LLMService, get_llm_service  # noqa: E402


class DeterministicTestEmbeddingService(EmbeddingService):
    """
    Fast, offline-safe 384-d embedding service using token-hashed projections + FAISS IndexFlatIP.
    Preserves semantic token overlap properties and L2 normalization without network calls.
    """

    def encode_texts(self, texts: List[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        # Group related concepts into shared buckets so semantic tests behave realistically
        synonym_groups = {
            "ai": ["ai", "llm", "llms", "language", "conversational", "assistant", "gemini", "rag", "agent"],
            "retrieval": ["retrieval", "retrieve", "search", "semantic", "vector", "faiss", "embedding", "embeddings", "similarity", "nearest"],
            "python_api": ["python", "fastapi", "rest", "api", "apis", "microservice", "microservices", "backend", "server"],
            "database": ["sql", "sqlite", "postgresql", "orm", "sqlalchemy", "relational", "database", "tables"],
            "frontend": ["react", "ui", "frontend", "interface", "interfaces", "css", "javascript", "typescript", "accessible", "accessibility"],
            "devops": ["docker", "kubernetes", "ci/cd", "terraform", "cloud", "monitoring", "alerts", "deployments"],
            "testing": ["pytest", "test", "tests", "evaluation", "validate", "validation", "json", "schema", "schemas", "hallucination"],
        }
        token_to_group = {}
        for group, words in synonym_groups.items():
            for w in words:
                token_to_group[w] = group

        for text in texts:
            vec = np.zeros(self.dimension, dtype=np.float32)
            tokens = [t.strip(".,:;()[]{}\"'").lower() for t in text.split()]
            for tok in tokens:
                if not tok:
                    continue
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % self.dimension
                vec[idx] += 1.0
                if tok in token_to_group:
                    g = token_to_group[tok]
                    g_digest = hashlib.sha256(g.encode("utf-8")).digest()
                    g_idx = int.from_bytes(g_digest[:2], "big") % self.dimension
                    vec[g_idx] += 2.5

            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm
            else:
                vec[0] = 1.0 / math.sqrt(1.0)
            vectors.append(vec.tolist())
        return vectors


@pytest.fixture()
def db_session(tmp_path):
    """Create a fresh isolated SQLite database for each test."""
    db_file = tmp_path / "test_matchmind.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def embedding_service():
    return DeterministicTestEmbeddingService()


@pytest.fixture()
def seeded_db(db_session, embedding_service):
    """SQLite database pre-populated with the 25 sample jobs."""
    csv_path = BACKEND_DIR.parent / "data" / "sample_jobs.csv"
    source = CSVJobSource.from_file(csv_path, default_is_sample=True, source_label="sample_csv")
    upsert_jobs(db=db_session, job_payloads=source.fetch_jobs(), embedding_service=embedding_service)
    return db_session


@pytest.fixture()
def client(seeded_db, embedding_service):
    """FastAPI TestClient wired to isolated test DB, deterministic embeddings, and offline LLM stub."""
    def override_get_db():
        yield seeded_db

    def override_embedding_service():
        return embedding_service

    def override_llm_service():
        return LLMService(api_key="")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_embedding_service] = override_embedding_service
    app.dependency_overrides[get_llm_service] = override_llm_service
    app.state.skip_lifespan_bootstrap = True

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client

    app.state.skip_lifespan_bootstrap = False
    app.dependency_overrides.clear()
