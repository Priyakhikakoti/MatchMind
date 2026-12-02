"""Tests for job CRUD, sample data labeling, and CSV import."""

import io


def test_seeded_sample_jobs_exist_and_are_labeled(client):
    resp = client.get("/api/jobs")
    assert resp.status_code == 200
    jobs = resp.json()
    assert len(jobs) == 25
    assert all(job["is_sample_data"] is True for job in jobs)
    assert all(job["has_embedding"] is True for job in jobs)


def test_job_crud_and_conditional_embedding_regeneration(client, seeded_db):
    # Create job
    create_resp = client.post(
        "/api/jobs",
        json={
            "job_id": "CUSTOM-101",
            "title": "Junior Python Platform Engineer",
            "company": "Example Corp",
            "description": "Build reliable FastAPI microservices and PostgreSQL pipelines.",
            "required_skills": ["Python", "FastAPI", "PostgreSQL"],
            "experience_level": "Entry-Level",
            "location": "Remote",
            "employment_type": "Full-time",
            "date_posted": "2026-12-01",
            "is_sample_data": False,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["job_id"] == "CUSTOM-101"
    assert created["has_embedding"] is True

    # Update only date_posted (does not alter searchable text hash) -> embedding stays cached
    from app.models.job import Job

    job_row = seeded_db.query(Job).filter(Job.job_id == "CUSTOM-101").first()
    original_hash = job_row.content_hash

    update_meta = client.put("/api/jobs/CUSTOM-101", json={"date_posted": "2026-12-02"})
    assert update_meta.status_code == 200
    seeded_db.refresh(job_row)
    assert job_row.content_hash == original_hash

    # Update description -> content hash updates and embedding regenerates
    update_desc = client.put(
        "/api/jobs/CUSTOM-101",
        json={"description": "Build Kubernetes deployment pipelines and Terraform modules for cloud infrastructure."},
    )
    assert update_desc.status_code == 200
    seeded_db.refresh(job_row)
    assert job_row.content_hash != original_hash

    # Delete job
    del_resp = client.delete("/api/jobs/CUSTOM-101")
    assert del_resp.status_code == 204
    assert client.get("/api/jobs/CUSTOM-101").status_code == 404


def test_csv_job_import(client):
    csv_content = (
        "job_id,title,company,description,required_skills,experience_level,location,employment_type,date_posted,is_sample_data\n"
        "CSV-001,AI Systems Developer,Demo Labs,\"Build retrieval augmented generation pipelines and Python REST services.\",Python;FAISS;FastAPI,Mid-Level,Remote,Full-time,2026-12-01,false\n"
    )
    files = {"file": ("jobs.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}
    resp = client.post("/api/jobs/import-csv", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["imported_count"] == 1
    assert data["embeddings_generated"] == 1
    assert client.get("/api/jobs/CSV-001").status_code == 200
