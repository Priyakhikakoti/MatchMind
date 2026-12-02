"""Tests for offline evaluation metrics, structured validation, and hallucination checks."""

from app.services.evaluation_service import (
    compute_ndcg_at_k,
    compute_precision_at_k,
    compute_recall_at_k,
)


def test_retrieval_metric_formulas():
    retrieved = ["J1", "J2", "J3", "J4", "J5"]
    relevant = {"J1", "J3", "J6"}
    grades = {"J1": 3, "J3": 2, "J6": 1}

    assert compute_precision_at_k(retrieved, relevant, k=5) == 0.4
    assert compute_recall_at_k(retrieved, relevant, k=5) == round(2 / 3, 4)
    ndcg = compute_ndcg_at_k(retrieved, grades, k=5)
    assert 0.0 < ndcg <= 1.0


def test_evaluation_endpoint_runs_reproducibly(client):
    resp = client.post("/api/evaluation/run")
    assert resp.status_code == 200
    report = resp.json()
    assert report["total_retrieval_cases"] == 6
    assert report["structured_output_pass_rate"] == 1.0
    assert report["hallucination_guard_pass_rate"] == 1.0
    assert 0.0 <= report["semantic_summary"]["ndcg_at_k"] <= 1.0
    assert 0.0 <= report["keyword_summary"]["ndcg_at_k"] <= 1.0
