"""
LLM-powered recruitment assistant orchestrating:
1. Structured filter extraction (Pydantic).
2. Persistent candidate-isolated memory (remembered preferences + recent turns).
3. Controlled Gemini function calling routed through `ToolDispatcher`.
4. Hallucination check verifying cited job IDs actually came from tool outputs.
5. Honest fallback when Gemini API key is missing or rate-limited.
"""

import logging
import re
from typing import Dict, List, Optional, Set, Tuple

from google.genai import types
from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.schemas.chat import ChatResponse, StructuredSearchFilter, ToolCallTrace
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService, LLMUnavailableError
from app.services.memory_service import MemoryService
from app.tools.dispatcher import ToolDispatcher, get_gemini_tool_declarations

logger = logging.getLogger(__name__)

JOB_ID_PATTERN = re.compile(r"\b(?:SAMPLE|JOB)-[A-Z0-9]{2,12}\b")


def extract_referenced_job_ids(text: str) -> List[str]:
    """Find job IDs mentioned in an assistant message while preserving order."""
    seen: Set[str] = set()
    ordered: List[str] = []
    for match in JOB_ID_PATTERN.findall(text or ""):
        if match not in seen:
            seen.add(match)
            ordered.append(match)
    return ordered


def detect_hallucinated_job_ids(response_text: str, observed_job_ids: Set[str]) -> List[str]:
    """Return any job IDs cited in the response that were NOT returned by validated tools."""
    cited = extract_referenced_job_ids(response_text)
    return [jid for jid in cited if jid not in observed_job_ids]


def _extract_filters_heuristic(
    message: str,
    remembered_prefs: Dict[str, str],
) -> StructuredSearchFilter:
    """Rule-based structured filter extractor used when Gemini is unavailable."""
    lower = message.lower().strip()
    words = re.findall(r"[a-zA-Z0-9\+\#]+", lower)

    # Check if message is too vague (e.g., "hi", "help me", "find jobs")
    vague_phrases = {"hi", "hello", "hey", "help", "find jobs", "find me a job", "jobs", "search"}
    if lower in vague_phrases or (len(words) <= 2 and not any(k in lower for k in ["python", "react", "ml", "ai", "data", "backend", "frontend", "remote"])):
        return StructuredSearchFilter(
            query=message,
            location=remembered_prefs.get("preferred_location"),
            experience_level=remembered_prefs.get("preferred_experience_level"),
            needs_clarification=True,
            clarifying_question=(
                "Could you share what type of engineering role, key skills, or preferred location "
                "(e.g., Remote, Entry-Level Python/AI) you are targeting?"
            ),
        )

    location: Optional[str] = None
    for loc in ["Remote", "San Francisco", "New York", "Bengaluru", "London", "Austin", "Seattle", "Toronto", "Boston", "Chicago"]:
        if loc.lower() in lower:
            location = loc
            break
    if not location:
        location = remembered_prefs.get("preferred_location")

    exp_level: Optional[str] = None
    if "intern" in lower:
        exp_level = "Internship"
    elif any(k in lower for k in ["entry", "junior", "graduate", "fresher"]):
        exp_level = "Entry-Level"
    elif "senior" in lower or "staff" in lower:
        exp_level = "Senior"
    elif "mid" in lower:
        exp_level = "Mid-Level"
    elif "lead" in lower:
        exp_level = "Lead"
    if not exp_level:
        exp_level = remembered_prefs.get("preferred_experience_level")

    return StructuredSearchFilter(
        query=message,
        location=location,
        experience_level=exp_level,
        needs_clarification=False,
        clarifying_question=None,
    )


def _extract_filters_with_llm(
    llm_service: LLMService,
    message: str,
    remembered_prefs: Dict[str, str],
) -> StructuredSearchFilter:
    """Use Gemini structured output to parse user intent and filters into Pydantic."""
    prompt = (
        f"Remembered candidate preferences from earlier turns: {remembered_prefs}\n"
        f"Latest user message: {message}\n\n"
        "Extract structured job search filters. Set needs_clarification=true ONLY if the user "
        "has not specified any role/skills/intent and there is no remembered search topic to build on. "
        "If the user refers to 'same location' or omits location/level, carry forward remembered preferences if appropriate."
    )
    return llm_service.generate_structured(
        prompt=prompt,
        schema=StructuredSearchFilter,
        system_instruction=(
            "You convert recruitment chat messages into structured search filters. "
            "Never invent preferences the user or memory did not state."
        ),
        temperature=0.0,
    )


def run_assistant_turn(
    db: Session,
    embedding_service: EmbeddingService,
    llm_service: LLMService,
    memory_service: MemoryService,
    candidate_id: str,
    user_message: str,
    conversation_id: Optional[str] = None,
) -> ChatResponse:
    """
    Execute one full conversational turn:
    1. Load candidate and candidate-isolated conversation.
    2. Extract structured search filters and update remembered preferences.
    3. If Gemini is available, run tool-calling agent loop via ToolDispatcher.
    4. Run hallucination check on cited job IDs.
    5. If Gemini is unavailable/fails, run validated local search_jobs fallback cleanly.
    """
    candidate = db.query(Candidate).filter(Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise ValueError(f"Candidate '{candidate_id}' not found.")

    conversation = memory_service.get_or_create_conversation(
        db=db,
        candidate_id=candidate_id,
        conversation_id=conversation_id,
    )

    recent_messages = memory_service.get_recent_messages(
        db=db, conversation_id=conversation.conversation_id, limit=10
    )
    remembered_prefs = dict(conversation.remembered_preferences or {})

    # Step 1: Extract structured filters (LLM when available, heuristic otherwise)
    structured_filters: StructuredSearchFilter
    if llm_service.is_available:
        try:
            structured_filters = _extract_filters_with_llm(
                llm_service, user_message, remembered_prefs
            )
        except LLMUnavailableError:
            structured_filters = _extract_filters_heuristic(user_message, remembered_prefs)
    else:
        structured_filters = _extract_filters_heuristic(user_message, remembered_prefs)

    # Persist user message and updated preferences
    memory_service.append_message(
        db=db,
        conversation=conversation,
        role="user",
        content=user_message,
        structured_filters=structured_filters,
    )
    remembered_prefs = memory_service.update_remembered_preferences(
        db=db,
        conversation=conversation,
        extracted_filters=structured_filters,
    )

    dispatcher = ToolDispatcher(
        db=db,
        embedding_service=embedding_service,
        active_candidate_id=candidate_id,
    )

    # Step 2: Handle clarifying question early if request is genuinely ambiguous
    if structured_filters.needs_clarification and structured_filters.clarifying_question:
        reply = structured_filters.clarifying_question
        memory_service.append_message(
            db=db,
            conversation=conversation,
            role="assistant",
            content=reply,
            tool_calls=[],
        )
        return ChatResponse(
            conversation_id=conversation.conversation_id,
            candidate_id=candidate_id,
            assistant_message=reply,
            llm_available=llm_service.is_available,
            fallback_used=not llm_service.is_available,
            structured_filters=structured_filters,
            tool_calls=[],
            referenced_job_ids=[],
            remembered_preferences=remembered_prefs,
        )

    # Step 3: Run Gemini function-calling agent when API key is configured
    if llm_service.is_available:
        system_instruction = (
            "You are MatchMind AI, an honest, grounded AI recruitment assistant.\n"
            f"Active Candidate ID: {candidate_id} ({candidate.full_name}).\n"
            f"Remembered Preferences: {remembered_prefs}.\n"
            "Rules:\n"
            "1. ALWAYS call backend tools (`search_jobs`, `get_candidate_profile`, `compare_candidate_to_job`, `get_job_details`) "
            "before recommending or discussing any job.\n"
            "2. NEVER invent jobs, companies, job_ids, qualifications, or hiring probabilities.\n"
            "3. Clearly note when jobs are labeled as [SAMPLE] demonstration data.\n"
            "4. For every recommended job, cite its exact `job_id`, explain why it matches the candidate's profile, "
            "and explicitly list missing skills or experience/location gaps.\n"
            "5. Keep recommendations concise, structured, and helpful."
        )

        contents: List[types.Content] = []
        for msg in recent_messages:
            role = "user" if msg.role == "user" else "model"
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=msg.content)])
            )
        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            f"User request: {user_message}\n"
                            f"Extracted filters: query='{structured_filters.query}', "
                            f"location={structured_filters.location}, "
                            f"experience_level={structured_filters.experience_level}"
                        )
                    )
                ],
            )
        )

        try:
            assistant_text, raw_traces = llm_service.run_tool_calling_conversation(
                contents=contents,
                tool_declarations=get_gemini_tool_declarations(),
                system_instruction=system_instruction,
                execute_tool_fn=dispatcher.execute,
                max_steps=6,
            )

            # Hallucination guard: verify all cited job IDs actually appeared in tool outputs
            invalid_ids = detect_hallucinated_job_ids(assistant_text, dispatcher.observed_job_ids)
            if invalid_ids:
                logger.warning("Hallucinated job IDs detected and flagged: %s", invalid_ids)
                assistant_text += (
                    f"\n\n[Verification Notice: Removed or flagged unverified job IDs not returned by the database: {', '.join(invalid_ids)}]"
                )

            referenced_ids = [
                jid for jid in extract_referenced_job_ids(assistant_text)
                if jid in dispatcher.observed_job_ids
            ]

            memory_service.append_message(
                db=db,
                conversation=conversation,
                role="assistant",
                content=assistant_text,
                tool_calls=raw_traces,
            )

            return ChatResponse(
                conversation_id=conversation.conversation_id,
                candidate_id=candidate_id,
                assistant_message=assistant_text,
                llm_available=True,
                fallback_used=False,
                structured_filters=structured_filters,
                tool_calls=[ToolCallTrace(**t) for t in raw_traces],
                referenced_job_ids=referenced_ids,
                remembered_preferences=remembered_prefs,
            )
        except LLMUnavailableError as exc:
            logger.warning("Gemini unavailable during chat turn, using honest fallback: %s", exc)
            fallback_reason = str(exc)
    else:
        fallback_reason = "GEMINI_API_KEY is not configured."

    # Step 4: Honest local-only fallback (never fabricates LLM reasoning)
    search_query = structured_filters.query or remembered_prefs.get("last_search_topic") or "software engineer"
    search_result, search_trace = dispatcher.execute(
        "search_jobs",
        {
            "query": search_query,
            "location": structured_filters.location,
            "experience_level": structured_filters.experience_level,
            "top_k": 5,
        },
    )
    traces = [search_trace]
    jobs = search_result.get("jobs", [])

    # If filters were too strict and returned 0 jobs, retry without location/level filters
    if not jobs and (structured_filters.location or structured_filters.experience_level):
        search_result, broad_trace = dispatcher.execute(
            "search_jobs",
            {"query": search_query, "top_k": 5},
        )
        traces.append(broad_trace)
        jobs = search_result.get("jobs", [])

    lines = [
        f"Gemini LLM explanations are currently unavailable ({fallback_reason}).",
        "However, local semantic search and deterministic matching still ran against the database:\n",
    ]
    referenced_ids: List[str] = []
    if not jobs:
        lines.append("No matching jobs were found for those filters. Try broadening your query or location.")
    else:
        for idx, job in enumerate(jobs[:3], start=1):
            jid = job["job_id"]
            referenced_ids.append(jid)
            comp_res, comp_trace = dispatcher.execute(
                "compare_candidate_to_job",
                {"candidate_id": candidate_id, "job_id": jid},
            )
            traces.append(comp_trace)
            matched = ", ".join(comp_res.get("matched_skills", [])) or "None"
            missing = ", ".join(comp_res.get("missing_skills", [])) or "None"
            final_score = comp_res.get("scores", {}).get("final_score", job["semantic_similarity"])
            lines.append(
                f"{idx}. **{job['title']}** (`{jid}`) — {job['company']} | {job['location']} | {job['experience_level']}\n"
                f"   - Overall heuristic match score: {final_score:.2f} (not a hiring probability)\n"
                f"   - Matched skills: {matched}\n"
                f"   - Missing skills: {missing}"
            )

    fallback_message = "\n".join(lines)
    memory_service.append_message(
        db=db,
        conversation=conversation,
        role="assistant",
        content=fallback_message,
        tool_calls=traces,
    )

    return ChatResponse(
        conversation_id=conversation.conversation_id,
        candidate_id=candidate_id,
        assistant_message=fallback_message,
        llm_available=False,
        fallback_used=True,
        structured_filters=structured_filters,
        tool_calls=[ToolCallTrace(**t) for t in traces],
        referenced_job_ids=referenced_ids,
        remembered_preferences=remembered_prefs,
    )
