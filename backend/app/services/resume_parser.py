"""
PDF Resume extraction and structured candidate profile parsing.

Workflow:
1. Validate uploaded PDF (size, extension, %PDF magic bytes).
2. Extract raw text using `pypdf`.
3. Use Gemini structured outputs (`ExtractedResumeProfile`) when configured.
4. Fall back transparently to deterministic regex/keyword extraction if Gemini
   is unavailable, flagging `extraction_method="deterministic_fallback"` so the user
   knows to review the fields carefully.
"""

import io
import logging
import re
from typing import List, Tuple

from pypdf import PdfReader

from app.schemas.candidate import ExtractedResumeProfile, ResumeUploadResponse
from app.services.llm_service import LLMService, LLMUnavailableError

logger = logging.getLogger(__name__)

COMMON_LANGUAGES = [
    "Python", "JavaScript", "TypeScript", "Java", "C++", "C#", "Go", "Rust",
    "SQL", "HTML", "CSS", "Kotlin", "Swift", "Ruby", "PHP", "Bash",
]

COMMON_SKILLS = [
    "FastAPI", "React", "Vite", "Django", "Flask", "Node.js", "Express",
    "SQLAlchemy", "PostgreSQL", "SQLite", "Docker", "Kubernetes", "Terraform",
    "AWS", "GCP", "Azure", "PyTorch", "TensorFlow", "Sentence Transformers",
    "FAISS", "RAG", "LLM Prompting", "Prompt Engineering", "LLM Tool Calling",
    "Pydantic", "Pytest", "Playwright", "Git", "CI/CD", "REST APIs",
    "Machine Learning", "NLP", "Data Cleaning", "Pandas", "Airflow", "Apache Spark",
    "Linux", "Redis", "Kafka", "GraphQL", "Vector Search", "Information Retrieval",
]


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> Tuple[str, int]:
    """Extract text from PDF bytes using pypdf. Returns (extracted_text, page_count)."""
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Invalid file content: file does not start with a valid %PDF header.")

    reader = PdfReader(io.BytesIO(pdf_bytes))
    page_count = len(reader.pages)
    if page_count == 0:
        raise ValueError("Uploaded PDF contains zero pages.")

    pages_text: List[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages_text.append(text.strip())

    combined = "\n\n".join(pages_text).strip()
    if not combined:
        raise ValueError(
            "No selectable text could be extracted from this PDF (it may be a scanned image)."
        )
    return combined, page_count


def _extract_deterministic_fallback(raw_text: str) -> ExtractedResumeProfile:
    """Deterministic regex/keyword extractor used only when Gemini is unavailable."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    full_name = lines[0][:80] if lines else "Candidate"
    # Avoid treating an email or section header as a name
    if "@" in full_name or any(h in full_name.lower() for h in ["resume", "curriculum", "summary", "skills"]):
        full_name = "Candidate"

    email_match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", raw_text)
    email = email_match.group(0) if email_match else ""

    lower_text = raw_text.lower()
    langs = [lang for lang in COMMON_LANGUAGES if re.search(rf"(?<!\w){re.escape(lang.lower())}(?!\w)", lower_text)]
    skills = [sk for sk in COMMON_SKILLS if sk.lower() in lower_text]

    # Simple years of experience heuristic
    years_matches = re.findall(r"(\d+(?:\.\d+)?)\+?\s+years?\s+(?:of\s+)?experience", lower_text)
    years = float(years_matches[0]) if years_matches else 0.0

    if "intern" in lower_text and years <= 0.5:
        exp_level = "Internship"
    elif years >= 5:
        exp_level = "Senior"
    elif years >= 2:
        exp_level = "Mid-Level"
    else:
        exp_level = "Entry-Level"

    education = [
        line for line in lines
        if any(kw in line.lower() for kw in ["b.s", "b.tech", "bachelor", "master", "m.s", "university", "college", "degree"])
    ][:5]

    experience = [
        line for line in lines
        if any(kw in line.lower() for kw in ["engineer", "developer", "intern", "analyst", "software"])
        and line != full_name
    ][:6]

    projects = [
        line for line in lines
        if any(kw in line.lower() for kw in ["project", "built", "developed", "implemented"])
    ][:5]

    locations = []
    for loc in ["Remote", "San Francisco", "New York", "Bengaluru", "London", "Austin", "Seattle", "Toronto"]:
        if loc.lower() in lower_text:
            locations.append(loc)

    summary = " ".join(lines[1:4])[:400] if len(lines) > 1 else ""

    return ExtractedResumeProfile(
        full_name=full_name,
        email=email,
        summary=summary,
        skills=skills,
        programming_languages=langs,
        education=education,
        experience=experience,
        projects=projects,
        preferred_roles=[],
        location_preferences=locations,
        years_of_experience=years,
        experience_level=exp_level,
    )


def parse_resume_pdf(
    filename: str,
    pdf_bytes: bytes,
    llm_service: LLMService,
) -> ResumeUploadResponse:
    """
    Extract text from a PDF resume and parse it into a validated ExtractedResumeProfile.
    """
    raw_text, page_count = extract_text_from_pdf_bytes(pdf_bytes)
    preview = raw_text[:600] + ("..." if len(raw_text) > 600 else "")

    system_instruction = (
        "You are a precise resume information extractor. Extract ONLY facts explicitly stated "
        "in the provided resume text. Never invent companies, degrees, skills, or years of experience. "
        "If a field is not present, return an empty list or empty string."
    )
    prompt = (
        "Extract structured candidate information from the following resume text:\n\n"
        f"--- RESUME START ---\n{raw_text[:18000]}\n--- RESUME END ---"
    )

    try:
        if llm_service.is_available:
            extracted = llm_service.generate_structured(
                prompt=prompt,
                schema=ExtractedResumeProfile,
                system_instruction=system_instruction,
                temperature=0.0,
            )
            return ResumeUploadResponse(
                filename=filename,
                page_count=page_count,
                raw_text_preview=preview,
                raw_resume_text=raw_text,
                extraction_method="gemini_structured",
                warning=None,
                extracted_profile=extracted,
            )
    except LLMUnavailableError as exc:
        logger.warning("Falling back to deterministic resume parser: %s", exc)
        fallback_profile = _extract_deterministic_fallback(raw_text)
        return ResumeUploadResponse(
            filename=filename,
            page_count=page_count,
            raw_text_preview=preview,
            raw_resume_text=raw_text,
            extraction_method="deterministic_fallback",
            warning=f"Gemini extraction unavailable ({exc}). Used deterministic keyword parser—please review and edit fields before saving.",
            extracted_profile=fallback_profile,
        )

    fallback_profile = _extract_deterministic_fallback(raw_text)
    return ResumeUploadResponse(
        filename=filename,
        page_count=page_count,
        raw_text_preview=preview,
        raw_resume_text=raw_text,
        extraction_method="deterministic_fallback",
        warning="GEMINI_API_KEY is not configured. Used deterministic keyword parser—please review and edit fields before saving.",
        extracted_profile=fallback_profile,
    )
