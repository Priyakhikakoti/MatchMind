"""
Semantic retrieval (FAISS + Sentence Transformers) and lexical keyword baseline service.
"""

from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.job import Job
from app.services.embedding_service import EmbeddingService
from app.utils.text_utils import cosine_similarity, cosine_similarity_to_unit_interval, tokenize_keywords


def _matches_filters(
    job: Job,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
) -> bool:
    """Apply optional location and experience level filters."""
    if location and location.strip():
        loc_q = location.strip().lower()
        job_loc = (job.location or "").lower()
        if loc_q not in job_loc and not (loc_q == "remote" and "remote" in job_loc):
            return False

    if experience_level and experience_level.strip():
        exp_q = experience_level.strip().lower()
        job_exp = (job.experience_level or "").lower()
        if exp_q not in job_exp and job_exp not in exp_q:
            return False

    return True


def semantic_search_jobs(
    db: Session,
    embedding_service: EmbeddingService,
    query: str,
    top_k: int = 10,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
) -> List[Tuple[Job, float, List[str]]]:
    """
    Search jobs using dense vector embeddings and cosine similarity via FAISS.
    Falls back to direct NumPy cosine similarity if the FAISS index is empty.
    Returns list of (Job, cosine_score in [0, 1], matched_keywords_for_transparency).
    """
    query_vec = embedding_service.encode_text(query)

    if embedding_service.index_size == 0:
        embedding_service.rebuild_faiss_index(db)

    all_jobs: Dict[str, Job] = {j.job_id: j for j in db.query(Job).all()}
    if not all_jobs:
        return []

    faiss_hits = embedding_service.search_index(query_vec, top_k=len(all_jobs))
    query_tokens = set(tokenize_keywords(query))

    results: List[Tuple[Job, float, List[str]]] = []
    if faiss_hits:
        for job_id, score in faiss_hits:
            job = all_jobs.get(job_id)
            if not job or not _matches_filters(job, location, experience_level):
                continue
            job_tokens = set(tokenize_keywords(job.build_searchable_text()))
            overlap = sorted(query_tokens.intersection(job_tokens))
            results.append((job, score, overlap[:8]))
            if len(results) >= top_k:
                break
        return results

    # Direct cosine similarity fallback if FAISS index had zero vectors
    scored: List[Tuple[Job, float, List[str]]] = []
    for job in all_jobs.values():
        if not _matches_filters(job, location, experience_level):
            continue
        if not job.embedding:
            embedding_service.ensure_job_embedding(job)
        sim = cosine_similarity_to_unit_interval(cosine_similarity(query_vec, job.embedding or []))
        job_tokens = set(tokenize_keywords(job.build_searchable_text()))
        overlap = sorted(query_tokens.intersection(job_tokens))
        scored.append((job, round(sim, 4), overlap[:8]))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:top_k]


def keyword_search_jobs(
    db: Session,
    query: str,
    top_k: int = 10,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
) -> List[Tuple[Job, float, List[str]]]:
    """
    Baseline lexical keyword search using weighted token overlap (title, skills, description).
    Used for side-by-side comparison and evaluation against semantic vector retrieval.
    """
    query_tokens = tokenize_keywords(query)
    if not query_tokens:
        return []
    unique_query_tokens = set(query_tokens)

    jobs = db.query(Job).all()
    scored: List[Tuple[Job, float, List[str]]] = []

    for job in jobs:
        if not _matches_filters(job, location, experience_level):
            continue

        title_tokens = set(tokenize_keywords(job.title))
        skill_tokens = set(tokenize_keywords(" ".join(job.required_skills or [])))
        desc_tokens = set(tokenize_keywords(job.description))

        matched: List[str] = []
        weighted_hits = 0.0
        max_possible = float(len(unique_query_tokens)) * 2.0  # title/skill match = 2.0, desc = 1.0

        for tok in unique_query_tokens:
            if tok in title_tokens or tok in skill_tokens:
                weighted_hits += 2.0
                matched.append(tok)
            elif tok in desc_tokens:
                weighted_hits += 1.0
                matched.append(tok)

        score = round(min(1.0, weighted_hits / max_possible), 4) if max_possible > 0 else 0.0
        if score > 0.0:
            scored.append((job, score, sorted(matched)))

    scored.sort(key=lambda item: (item[1], len(item[2])), reverse=True)
    return scored[:top_k]
