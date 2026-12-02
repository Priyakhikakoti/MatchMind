"""
Controlled backend tool dispatcher.

Security & reliability guarantees:
- Only tools explicitly listed in APPROVED_TOOL_NAMES can be invoked.
- Every tool argument dict is validated with a strict Pydantic model before execution.
- Candidate-scoped tools enforce `active_candidate_id` isolation.
- Tracks every job_id actually returned by tools so the agent can prevent hallucinated IDs.
"""

import logging
from typing import Any, Dict, List, Set, Tuple

from google.genai import types
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.schemas.chat import ToolCallTrace
from app.services.embedding_service import EmbeddingService
from app.tools.candidate_tools import (
    CompareCandidateToJobArgs,
    GetCandidateProfileArgs,
    run_compare_candidate_to_job,
    run_get_candidate_profile,
)
from app.tools.job_tools import (
    GetJobDetailsArgs,
    SearchJobsArgs,
    run_get_job_details,
    run_search_jobs,
)

logger = logging.getLogger(__name__)

APPROVED_TOOL_NAMES = {
    "search_jobs",
    "get_job_details",
    "get_candidate_profile",
    "compare_candidate_to_job",
}


def get_gemini_tool_declarations() -> List[types.FunctionDeclaration]:
    """Return explicit Gemini FunctionDeclarations for all approved backend tools."""
    return [
        types.FunctionDeclaration(
            name="search_jobs",
            description="Search the job database using semantic similarity and optional location or experience_level filters.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(
                        type=types.Type.STRING,
                        description="Natural language query describing desired role, skills, or domain.",
                    ),
                    "location": types.Schema(
                        type=types.Type.STRING,
                        description="Optional city, region, or 'Remote'.",
                    ),
                    "experience_level": types.Schema(
                        type=types.Type.STRING,
                        description="Optional level: Internship, Entry-Level, Mid-Level, Senior, or Lead.",
                    ),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="get_job_details",
            description="Retrieve complete factual details for a specific job_id returned by search_jobs.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "job_id": types.Schema(
                        type=types.Type.STRING,
                        description="Exact job_id string, e.g. SAMPLE-001.",
                    ),
                },
                required=["job_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="get_candidate_profile",
            description="Retrieve the active candidate's profile skills, experience, projects, and preferences.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "candidate_id": types.Schema(
                        type=types.Type.STRING,
                        description="The active candidate_id.",
                    ),
                },
                required=["candidate_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="compare_candidate_to_job",
            description="Compute detailed matched skills, missing skills, and multi-signal compatibility scores between a candidate and a job.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "candidate_id": types.Schema(
                        type=types.Type.STRING,
                        description="The active candidate_id.",
                    ),
                    "job_id": types.Schema(
                        type=types.Type.STRING,
                        description="The target job_id to compare against.",
                    ),
                },
                required=["candidate_id", "job_id"],
            ),
        ),
    ]


class ToolDispatcher:
    """Validates and executes approved backend tools on behalf of the LLM agent."""

    def __init__(
        self,
        db: Session,
        embedding_service: EmbeddingService,
        active_candidate_id: str,
    ):
        self.db = db
        self.embedding_service = embedding_service
        self.active_candidate_id = active_candidate_id
        self.observed_job_ids: Set[str] = set()

    def execute(self, tool_name: str, raw_args: Dict[str, Any]) -> Tuple[dict, dict]:
        """
        Validate tool name and arguments, execute safely, and return (result_dict, trace_dict).
        """
        if tool_name not in APPROVED_TOOL_NAMES:
            msg = f"Tool '{tool_name}' is not in the approved tool allowlist."
            logger.warning("Rejected unapproved tool call: %s", tool_name)
            trace = ToolCallTrace(
                tool_name=tool_name,
                arguments=raw_args,
                status="rejected",
                summary=msg,
            )
            return {"error": msg}, trace.model_dump()

        try:
            if tool_name == "search_jobs":
                args = SearchJobsArgs(**raw_args)
                result = run_search_jobs(self.db, self.embedding_service, args)
                for j in result.get("jobs", []):
                    self.observed_job_ids.add(j["job_id"])
                summary = f"Found {result['total_found']} jobs for query '{args.query}'."

            elif tool_name == "get_job_details":
                args = GetJobDetailsArgs(**raw_args)
                result = run_get_job_details(self.db, args)
                if "job_id" in result:
                    self.observed_job_ids.add(result["job_id"])
                    summary = f"Loaded details for {result['job_id']} ({result['title']})."
                else:
                    summary = result.get("error", "Job not found.")

            elif tool_name == "get_candidate_profile":
                args = GetCandidateProfileArgs(**raw_args)
                result = run_get_candidate_profile(self.db, args, self.active_candidate_id)
                summary = f"Loaded profile for candidate {args.candidate_id}."

            elif tool_name == "compare_candidate_to_job":
                args = CompareCandidateToJobArgs(**raw_args)
                result = run_compare_candidate_to_job(
                    self.db, self.embedding_service, args, self.active_candidate_id
                )
                if "job_id" in result:
                    self.observed_job_ids.add(result["job_id"])
                    summary = (
                        f"Compared candidate {args.candidate_id} to {args.job_id} "
                        f"(final score {result['scores']['final_score']:.2f})."
                    )
                else:
                    summary = result.get("error", "Comparison failed.")

            else:
                raise ValueError(f"Unhandled tool '{tool_name}'.")

            trace = ToolCallTrace(
                tool_name=tool_name,
                arguments=raw_args,
                status="success",
                summary=summary,
            )
            return result, trace.model_dump()

        except ValidationError as exc:
            msg = f"Invalid arguments for tool '{tool_name}': {exc.errors()[0]['msg']}"
            logger.warning(msg)
            trace = ToolCallTrace(
                tool_name=tool_name,
                arguments=raw_args,
                status="rejected",
                summary=msg,
            )
            return {"error": msg}, trace.model_dump()

        except PermissionError as exc:
            msg = str(exc)
            logger.warning("Permission denied in tool '%s': %s", tool_name, msg)
            trace = ToolCallTrace(
                tool_name=tool_name,
                arguments=raw_args,
                status="rejected",
                summary=msg,
            )
            return {"error": msg}, trace.model_dump()

        except Exception as exc:
            msg = f"Tool execution error in '{tool_name}': {exc}"
            logger.exception(msg)
            trace = ToolCallTrace(
                tool_name=tool_name,
                arguments=raw_args,
                status="error",
                summary=msg,
            )
            return {"error": msg}, trace.model_dump()
