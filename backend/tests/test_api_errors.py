"""Tests for API input validation and error handling."""

import io


def test_reject_non_pdf_resume_upload(client):
    files = {"file": ("resume.txt", io.BytesIO(b"hello world"), "text/plain")}
    resp = client.post("/api/candidates/upload-resume", files=files)
    assert resp.status_code == 400
    assert "Only PDF files" in resp.json()["detail"]


def test_reject_corrupt_pdf_bytes(client):
    files = {"file": ("fake.pdf", io.BytesIO(b"NOT_A_REAL_PDF"), "application/pdf")}
    resp = client.post("/api/candidates/upload-resume", files=files)
    assert resp.status_code == 400
    assert "%PDF" in resp.json()["detail"]


def test_missing_candidate_and_job_return_404(client):
    assert client.get("/api/candidates/missing-id").status_code == 404
    assert client.get("/api/jobs/missing-job").status_code == 404
    rank_resp = client.post("/api/search/rank", json={"candidate_id": "missing-id"})
    assert rank_resp.status_code == 404


def test_invalid_csv_extension_rejected(client):
    files = {"file": ("jobs.json", io.BytesIO(b"{}"), "application/json")}
    resp = client.post("/api/jobs/import-csv", files=files)
    assert resp.status_code == 400
