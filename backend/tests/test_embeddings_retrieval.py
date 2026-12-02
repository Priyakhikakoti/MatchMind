"""Tests for cosine similarity, embedding sync, semantic retrieval, and keyword baseline."""

from app.utils.text_utils import cosine_similarity


def test_cosine_similarity_math():
    assert round(cosine_similarity([1.0, 0.0], [1.0, 0.0]), 4) == 1.0
    assert round(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 4) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_semantic_search_and_keyword_comparison(client):
    resp = client.post(
        "/api/search/compare",
        json={
            "query": "conversational assistant retrieving documents with vector similarity and JSON validation",
            "top_k": 5,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["semantic_results"]) == 5
    sem_ids = [r["job"]["job_id"] for r in data["semantic_results"]]
    # SAMPLE-001 or SAMPLE-009 should rank near the top semantically
    assert any(jid in sem_ids for jid in ["SAMPLE-001", "SAMPLE-009", "SAMPLE-003"])


def test_embeddings_rebuild_skips_unchanged_jobs(client):
    resp = client.post("/api/search/embeddings/rebuild")
    assert resp.status_code == 200
    stats = resp.json()
    assert stats["total_jobs"] == 25
    assert stats["regenerated_jobs"] == 0
    assert stats["skipped_unchanged_jobs"] == 25
    assert stats["faiss_index_size"] == 25
