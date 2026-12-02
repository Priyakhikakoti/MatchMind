"""Tests for candidate profile CRUD and embedding generation."""


def test_create_and_retrieve_candidate(client):
    payload = {
        "full_name": "Priya Nair",
        "email": "priya@example.com",
        "summary": "Final-year CS student building FastAPI and React AI apps.",
        "skills": ["FastAPI", "SQLAlchemy", "React", "FAISS"],
        "programming_languages": ["Python", "JavaScript", "SQL"],
        "education": ["B.Tech Computer Science, 2026"],
        "experience": ["Backend Intern at DemoTech"],
        "projects": ["MatchMind Prototype"],
        "preferred_roles": ["AI Engineer", "Backend Engineer"],
        "location_preferences": ["Remote", "Bengaluru"],
        "years_of_experience": 0.5,
        "experience_level": "Entry-Level",
    }

    create_resp = client.post("/api/candidates", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["full_name"] == "Priya Nair"
    assert created["has_embedding"] is True
    assert "Python" in created["programming_languages"]

    cand_id = created["candidate_id"]
    get_resp = client.get(f"/api/candidates/{cand_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["candidate_id"] == cand_id


def test_update_candidate_profile(client):
    create_resp = client.post(
        "/api/candidates",
        json={
            "full_name": "Alex Chen",
            "skills": ["Python"],
            "years_of_experience": 1.0,
            "experience_level": "Entry-Level",
        },
    )
    cand_id = create_resp.json()["candidate_id"]

    update_resp = client.put(
        f"/api/candidates/{cand_id}",
        json={
            "skills": ["Python", "FastAPI", "Docker"],
            "location_preferences": ["Remote"],
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert "Docker" in updated["skills"]
    assert updated["location_preferences"] == ["Remote"]
