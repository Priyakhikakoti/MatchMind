"""Tests for SQLite conversation memory, remembered preferences, clearing, and candidate isolation."""


def test_conversation_memory_and_candidate_isolation(client):
    cand_a = client.post("/api/candidates", json={"full_name": "Candidate A", "skills": ["Python"]}).json()
    cand_b = client.post("/api/candidates", json={"full_name": "Candidate B", "skills": ["React"]}).json()
    id_a = cand_a["candidate_id"]
    id_b = cand_b["candidate_id"]

    # Turn 1: states Remote + Entry-Level preference
    chat1 = client.post(
        "/api/chat",
        json={
            "candidate_id": id_a,
            "message": "Looking for Entry-Level Python AI jobs in Remote",
        },
    )
    assert chat1.status_code == 200
    body1 = chat1.json()
    conv_id = body1["conversation_id"]
    assert body1["fallback_used"] is True  # No Gemini key in test fixture
    assert body1["remembered_preferences"].get("preferred_location") == "Remote"
    assert body1["remembered_preferences"].get("preferred_experience_level") == "Entry-Level"

    # Turn 2: omits location -> remembers Remote from conversation memory
    chat2 = client.post(
        "/api/chat",
        json={
            "candidate_id": id_a,
            "conversation_id": conv_id,
            "message": "Show me backend FastAPI roles too",
        },
    )
    assert chat2.status_code == 200
    assert chat2.json()["remembered_preferences"].get("preferred_location") == "Remote"

    # Candidate B cannot view Candidate A's conversation
    forbidden_get = client.get(f"/api/chat/conversations/{conv_id}?candidate_id={id_b}")
    assert forbidden_get.status_code == 403

    # Candidate A can view and then clear their conversation
    ok_get = client.get(f"/api/chat/conversations/{conv_id}?candidate_id={id_a}")
    assert ok_get.status_code == 200
    assert len(ok_get.json()["messages"]) == 4  # 2 user + 2 assistant

    del_resp = client.delete(f"/api/chat/conversations/{conv_id}?candidate_id={id_a}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/chat/conversations/{conv_id}?candidate_id={id_a}").status_code == 404
