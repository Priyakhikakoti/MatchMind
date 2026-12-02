"""Tests for multi-signal ranking and configurable weights."""


def test_ranking_signals_and_custom_weights(client):
    cand_resp = client.post(
        "/api/candidates",
        json={
            "full_name": "Meera Kulkarni",
            "summary": "Entry-level AI and Python backend engineer.",
            "skills": ["FastAPI", "Pydantic", "SQL", "Vector Search", "LLM Prompting"],
            "programming_languages": ["Python"],
            "preferred_roles": ["Junior AI Application Engineer"],
            "location_preferences": ["Remote"],
            "years_of_experience": 1.0,
            "experience_level": "Entry-Level",
        },
    )
    cand_id = cand_resp.json()["candidate_id"]

    rank_resp = client.post(
        "/api/search/rank",
        json={
            "candidate_id": cand_id,
            "top_k": 5,
            "weights": {
                "semantic_weight": 0.30,
                "skills_weight": 0.45,
                "experience_weight": 0.15,
                "location_weight": 0.10,
            },
        },
    )
    assert rank_resp.status_code == 200
    body = rank_resp.json()
    assert "not hiring probabilities" in body["disclaimer"].lower()
    assert len(body["results"]) == 5

    top_job_ids = [item["job"]["job_id"] for item in body["results"]]
    assert "SAMPLE-001" in top_job_ids

    top_item = body["results"][0]
    assert 0.0 <= top_item["breakdown"]["final_score"] <= 1.0
    assert isinstance(top_item["matched_skills"], list)
    assert isinstance(top_item["missing_skills"], list)
