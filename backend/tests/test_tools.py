"""Tests for controlled backend tool dispatcher, validation, and candidate isolation."""

from app.models.candidate import Candidate
from app.tools.dispatcher import ToolDispatcher


def test_tool_dispatcher_rejects_unapproved_tool(seeded_db, embedding_service):
    dispatcher = ToolDispatcher(seeded_db, embedding_service, active_candidate_id="cand-1")
    result, trace = dispatcher.execute("execute_sql", {"query": "DROP TABLE jobs;"})
    assert "error" in result
    assert trace["status"] == "rejected"


def test_tool_dispatcher_validates_arguments(seeded_db, embedding_service):
    dispatcher = ToolDispatcher(seeded_db, embedding_service, active_candidate_id="cand-1")
    # Missing required 'query' argument
    result, trace = dispatcher.execute("search_jobs", {"location": "Remote"})
    assert "error" in result
    assert trace["status"] == "rejected"


def test_tool_dispatcher_enforces_candidate_isolation(seeded_db, embedding_service):
    cand_a = Candidate(candidate_id="cand-A", full_name="Alice", skills=["Python"])
    cand_b = Candidate(candidate_id="cand-B", full_name="Bob", skills=["Go"])
    seeded_db.add_all([cand_a, cand_b])
    seeded_db.commit()

    dispatcher = ToolDispatcher(seeded_db, embedding_service, active_candidate_id="cand-A")

    # Allowed for own profile
    ok_res, ok_trace = dispatcher.execute("get_candidate_profile", {"candidate_id": "cand-A"})
    assert ok_trace["status"] == "success"
    assert ok_res["full_name"] == "Alice"

    # Denied for another candidate
    denied_res, denied_trace = dispatcher.execute("get_candidate_profile", {"candidate_id": "cand-B"})
    assert denied_trace["status"] == "rejected"
    assert "Access denied" in denied_res["error"]

    # Valid job comparison
    comp_res, comp_trace = dispatcher.execute(
        "compare_candidate_to_job",
        {"candidate_id": "cand-A", "job_id": "SAMPLE-001"},
    )
    assert comp_trace["status"] == "success"
    assert comp_res["job_id"] == "SAMPLE-001"
    assert "SAMPLE-001" in dispatcher.observed_job_ids
