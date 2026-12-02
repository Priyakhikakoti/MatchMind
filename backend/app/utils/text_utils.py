"""Utility helpers for text processing, hashing, skill normalization, and cosine similarity."""

import hashlib
import re
from typing import Iterable, List, Sequence, Set, Tuple

import numpy as np


# Common aliases so "js" matches "JavaScript", "py" matches "Python", etc.
SKILL_ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "genai": "generative ai",
    "llms": "llm",
    "large language models": "llm",
    "llm prompting": "prompt engineering",
    "rest": "rest apis",
    "restful apis": "rest apis",
    "react.js": "react",
    "reactjs": "react",
    "node": "node.js",
    "nodejs": "node.js",
}


def compute_text_hash(text: str) -> str:
    """Return a deterministic SHA-256 hex digest used to detect content changes."""
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def normalize_skill(skill: str) -> str:
    """Normalize a single skill string for fair set comparison."""
    cleaned = re.sub(r"\s+", " ", skill.strip().lower())
    return SKILL_ALIASES.get(cleaned, cleaned)


def normalize_skill_set(skills: Iterable[str]) -> Set[str]:
    """Normalize an iterable of skills into a deduplicated set."""
    return {normalize_skill(s) for s in skills if s and s.strip()}


def parse_semicolon_or_comma_list(raw: str) -> List[str]:
    """Split semicolon- or comma-delimited strings into clean unique items."""
    if not raw:
        return []
    parts = re.split(r"[;,|]", raw)
    seen = set()
    result = []
    for part in parts:
        cleaned = part.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            result.append(cleaned)
    return result


def tokenize_keywords(text: str) -> List[str]:
    """Extract lowercase alphanumeric/tech tokens for keyword baseline search."""
    if not text:
        return []
    # Keep tokens like c++, c#, node.js, all-minilm-l6-v2
    tokens = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9\+\#\.\-]*", text.lower())
    stopwords = {
        "a", "an", "the", "and", "or", "in", "on", "at", "to", "for", "of",
        "with", "by", "as", "is", "are", "be", "that", "this", "from", "into",
        "using", "build", "work", "looking", "role", "job", "jobs", "i", "me", "my",
    }
    return [t for t in tokens if len(t) > 1 and t not in stopwords]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """
    Compute cosine similarity between two vectors:
        cos(theta) = (A . B) / (||A|| * ||B||)
    Returns a float clipped to [-1.0, 1.0]. Returns 0.0 if either vector has zero norm.
    """
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    if a.shape != b.shape or a.size == 0:
        return 0.0
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    score = float(np.dot(a, b) / (norm_a * norm_b))
    return max(-1.0, min(1.0, score))


def cosine_similarity_to_unit_interval(score: float) -> float:
    """Clamp cosine similarity from [-1, 1] into [0, 1] for interpretable relevance scoring."""
    return max(0.0, min(1.0, score))


def compute_skill_overlap(
    candidate_skills: Iterable[str],
    required_skills: Iterable[str],
) -> Tuple[float, List[str], List[str]]:
    """
    Compare candidate skills against job required skills.
    Returns (overlap_ratio in [0, 1], matched_display_skills, missing_display_skills).
    """
    req_list = [s.strip() for s in required_skills if s and s.strip()]
    if not req_list:
        return 0.5, [], []

    cand_norm = normalize_skill_set(candidate_skills)
    matched: List[str] = []
    missing: List[str] = []

    for req in req_list:
        norm_req = normalize_skill(req)
        # Direct match or substring match for compound skills (e.g., "Python" in "Python 3")
        is_match = norm_req in cand_norm or any(
            (norm_req in c or c in norm_req) and min(len(norm_req), len(c)) >= 3
            for c in cand_norm
        )
        if is_match:
            matched.append(req)
        else:
            missing.append(req)

    ratio = len(matched) / len(req_list)
    return round(ratio, 4), matched, missing
